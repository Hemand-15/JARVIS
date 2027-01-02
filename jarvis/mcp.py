"""MCP (Model Context Protocol) client: plug external skill libraries into JARVIS.

Servers are declared in data/mcp.json (the usual {"mcpServers": {...}} shape) or in
the JARVIS_MCP_SERVERS environment variable (JSON). Each server is either remote
("url", Streamable HTTP) or local ("command" + "args", stdio). Their tools appear
in JARVIS's toolbox namespaced as <server>__<tool>, next to its built-in tools.
Standard library only, like the rest of JARVIS.
"""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.request

PROTOCOL = "2024-11-05"
USER_AGENT = "JARVIS-MCP/2.0"


class McpError(ValueError):
    """An MCP server could not be reached or answered badly (a ValueError so the Toolbox reports it)."""


def _expand(text) -> str:
    return os.path.expandvars(str(text or ""))


def _clean(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", text or "")


def tool_name(server: str, tool: str) -> str:
    name = f"{_clean(server)}__{_clean(tool)}"
    return name[:64].rstrip("_") or "mcp_tool"


def _normalise(raw) -> dict:
    """Accept {"mcpServers": {...}}, {"servers": {...}|[...]}, [...] or {name: cfg}."""
    if isinstance(raw, dict) and isinstance(raw.get("mcpServers"), (dict, list)):
        raw = raw["mcpServers"]
    elif isinstance(raw, dict) and "servers" in raw:
        raw = raw["servers"]
    servers: dict[str, dict] = {}
    if isinstance(raw, dict):
        items = raw.items()
    elif isinstance(raw, list):
        items = [(entry.get("name", f"server{i}"), entry) for i, entry in enumerate(raw)
                 if isinstance(entry, dict)]
    else:
        return servers
    for name, cfg in items:
        if not isinstance(cfg, dict):
            continue
        cfg = dict(cfg)
        cfg.setdefault("name", name)
        servers[str(name)] = cfg
    return servers


class _Server:
    def __init__(self, cfg: dict):
        self.name = str(cfg.get("name") or "server")
        self.url = _expand(cfg.get("url") or "")
        self.command = _expand(cfg.get("command") or "")
        self.args = [str(a) for a in (cfg.get("args") or [])]
        self.headers = {str(k): _expand(v) for k, v in (cfg.get("headers") or {}).items()}
        self.env = {str(k): _expand(v) for k, v in (cfg.get("env") or {}).items()}
        self.enabled = cfg.get("enabled", True) is not False
        self.session_id: str | None = None
        self.initialised = False
        self.tools_cache: list[dict] | None = None
        self.last_error = ""
        self._next_id = 1
        self._lock = threading.Lock()
        self._proc = None
        self._lines: queue.Queue = queue.Queue()

    @property
    def transport(self) -> str:
        return "http" if self.url else "stdio" if self.command else "none"

    # ---------- transport ----------
    def _http(self, payload: dict, timeout: float = 60) -> dict | None:
        headers = {"Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream",
                   "User-Agent": USER_AGENT, **self.headers}
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        request = urllib.request.Request(
            self.url, data=json.dumps(payload).encode(), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if response.headers.get("Mcp-Session-Id"):
                    self.session_id = response.headers["Mcp-Session-Id"]
                body = response.read().decode("utf-8", "replace")
                kind = response.headers.get_content_type()
        except urllib.error.HTTPError as error:
            raise McpError(f"MCP server {self.name} answered HTTP {error.code}.") from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise McpError(f"I can't reach MCP server {self.name}: {getattr(error, 'reason', error)}") from None
        if not body.strip():
            return None
        if "event-stream" in kind:
            found = None
            for line in body.splitlines():
                if line.startswith("data:"):
                    try:
                        message = json.loads(line[5:])
                    except ValueError:
                        continue
                    if isinstance(message, dict) and message.get("id") == payload.get("id"):
                        found = message
            return found
        try:
            return json.loads(body)
        except ValueError:
            raise McpError(f"MCP server {self.name} sent an unreadable answer.") from None

    def _start_stdio(self) -> None:
        program = shutil.which(self.command) or self.command
        if os.name == "nt" and not program.lower().endswith((".exe", ".cmd", ".bat")):
            program = shutil.which(self.command + ".cmd") or program
        env = {**os.environ, **self.env}
        quiet = {"stdout": subprocess.PIPE, "stdin": subprocess.PIPE,
                 "stderr": subprocess.DEVNULL, "text": True, "bufsize": 1, "env": env}
        if os.name == "nt":
            quiet["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self._proc = subprocess.Popen([program, *self.args], **quiet)
        except OSError as error:
            raise McpError(f"I couldn't start MCP server {self.name} ({self.command}): {error}") from None

        def pump() -> None:
            try:
                for line in self._proc.stdout:  # type: ignore[union-attr]
                    self._lines.put(line)
            finally:
                self._lines.put("")

        threading.Thread(target=pump, daemon=True).start()

    def _stdio(self, payload: dict, timeout: float = 60) -> dict | None:
        if self._proc is None or self._proc.poll() is not None:
            self._start_stdio()
        try:
            self._proc.stdin.write(json.dumps(payload) + "\n")  # type: ignore[union-attr]
            self._proc.stdin.flush()
        except (OSError, ValueError) as error:
            raise McpError(f"MCP server {self.name} stopped responding: {error}") from None
        if "id" not in payload:
            return None
        while True:
            try:
                line = self._lines.get(timeout=timeout)
            except queue.Empty:
                raise McpError(f"MCP server {self.name} took too long to answer.") from None
            if not line:
                raise McpError(f"MCP server {self.name} exited unexpectedly.") from None
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if isinstance(message, dict) and message.get("id") == payload["id"]:
                return message

    def _send(self, payload: dict, timeout: float = 60) -> dict | None:
        if self.transport == "http":
            return self._http(payload, timeout)
        if self.transport == "stdio":
            return self._stdio(payload, timeout)
        raise McpError(f"MCP server {self.name} has no url or command configured.")

    def request(self, method: str, params: dict | None = None, timeout: float = 60) -> dict:
        payload: dict = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if method != "notifications/initialized":
            payload["id"] = self._next_id
            self._next_id += 1
        response = self._send(payload, timeout)
        if response is None:
            return {}
        if response.get("error"):
            detail = (response["error"] or {}).get("message") or "unknown error"
            raise McpError(f"MCP server {self.name} error on {method}: {detail}")
        result = response.get("result")
        return result if isinstance(result, dict) else {"result": result}

    # ---------- protocol ----------
    def _ensure(self) -> None:
        if self.initialised:
            return
        self.request("initialize", {
            "protocolVersion": PROTOCOL, "capabilities": {},
            "clientInfo": {"name": "JARVIS", "version": "2.0"}})
        self.request("notifications/initialized")
        self.initialised = True

    def list_tools(self) -> list[dict]:
        with self._lock:
            if self.tools_cache is not None:
                return self.tools_cache
            self._ensure()
            tools = self.request("tools/list").get("tools") or []
            self.tools_cache = [t for t in tools if isinstance(t, dict) and t.get("name")]
            self.last_error = ""
            return self.tools_cache

    def call(self, raw_name: str, arguments: dict) -> tuple[str, bool]:
        with self._lock:
            self._ensure()
            result = self.request("tools/call", {"name": raw_name, "arguments": arguments or {}})
        parts: list[str] = []
        for block in result.get("content") or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text" and block.get("text") is not None:
                parts.append(str(block["text"]))
            elif block.get("type") == "resource" and isinstance(block.get("resource"), dict):
                parts.append(str(block["resource"].get("text") or "[resource from MCP server]"))
            else:
                parts.append(f"[{block.get('type', 'data')} content from MCP server]")
        if isinstance(result.get("structuredContent"), (dict, list)):
            parts.append(json.dumps(result["structuredContent"], ensure_ascii=False))
        return "\n".join(parts) or "(the MCP server returned nothing)", bool(result.get("isError"))

    def close(self) -> None:
        if self._proc is not None:
            try:
                self._proc.terminate()
            except OSError:
                pass
            self._proc = None
        self.initialised = False
        self.tools_cache = None
        self.session_id = None


class McpHub:
    """All configured MCP servers, discovered lazily; failures never break chat."""

    def __init__(self, config_path=None, extra: dict | None = None):
        self.servers: dict[str, _Server] = {}
        if config_path is not None and config_path.exists():
            try:
                for name, cfg in _normalise(json.loads(
                        config_path.read_text(encoding="utf-8-sig"))).items():
                    self.servers[name] = _Server(cfg)
            except (ValueError, OSError):
                pass  # a broken mcp.json just means no MCP servers, like no .env
        env_raw = os.getenv("JARVIS_MCP_SERVERS") or os.getenv("CLARK_MCP_SERVERS")
        if env_raw:
            try:
                for name, cfg in _normalise(json.loads(env_raw)).items():
                    self.servers[name] = _Server(cfg)
            except ValueError:
                pass
        for name, cfg in (extra or {}).items():
            self.servers[name] = _Server({**cfg, "name": name})
        self._map: dict[str, tuple[_Server, str]] = {}

    def names(self) -> list[str]:
        return [name for name, server in self.servers.items() if server.enabled]

    def tools(self) -> list[dict]:
        """Tool specs for the brain: [{"name", "description", "input_schema"}]."""
        specs = []
        for name in self.names():
            server = self.servers[name]
            try:
                discovered = server.list_tools()
            except McpError as error:
                server.last_error = str(error)
                continue
            for tool in discovered:
                full = tool_name(name, str(tool["name"]))
                self._map[full] = (server, str(tool["name"]))
                schema = tool.get("inputSchema") or tool.get("input_schema") or {}
                if not isinstance(schema, dict) or schema.get("type") != "object":
                    schema = {"type": "object", "properties": schema.get("properties") or {}}
                specs.append({
                    "name": full,
                    "description": f"[MCP skill library: {name}] {tool.get('description') or tool['name']}",
                    "input_schema": schema})
        return specs

    def has_tool(self, name: str) -> bool:
        if name in self._map:
            return True
        self.tools()
        return name in self._map

    def call(self, name: str, arguments: dict) -> tuple[str, bool]:
        if name not in self._map and not self.has_tool(name):
            raise McpError(f"There is no MCP tool called {name}.")
        server, raw_name = self._map[name]
        return server.call(raw_name, arguments)

    def status(self) -> list[dict]:
        known: dict[str, list[str]] = {}
        for full, (server, _raw) in self._map.items():
            known.setdefault(server.name, []).append(full)
        if self.names():
            try:
                self.tools()
            except Exception:
                pass
            for full, (server, _raw) in self._map.items():
                known.setdefault(server.name, [])
                if full not in known[server.name]:
                    known[server.name].append(full)
        return [{
            "name": server.name, "transport": server.transport,
            "enabled": server.enabled, "connected": server.initialised,
            "tools": known.get(server.name, []),
            "last_error": server.last_error,
        } for server in self.servers.values()]

    def close(self) -> None:
        for server in self.servers.values():
            server.close()
