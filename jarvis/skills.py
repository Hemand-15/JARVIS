"""Everyday JARVIS skills that need no API key: maths, units, weather, device status.

All standard library, in keeping with the rest of JARVIS. Weather uses the
free Open-Meteo service (no key). Maths uses a safe AST evaluator - never
eval() on model-written text.
"""
from __future__ import annotations

import ast
import json
import math
import os
import platform
import re
import shutil
import sys
import urllib.parse
from pathlib import Path

from . import internet

# ---------- calculator ----------
_FUNCS = {"sqrt": math.sqrt, "abs": abs, "round": round, "pow": pow,
          "log": math.log, "log10": math.log10, "floor": math.floor,
          "ceil": math.ceil, "min": min, "max": max}
_CONSTS = {"pi": math.pi, "e": math.e}
_OPS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
        ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
        ast.FloorDiv: lambda a, b: a // b, ast.Mod: lambda a, b: a % b,
        ast.Pow: lambda a, b: a ** b}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _eval(node.operand)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 999:
            raise ValueError("That power is too large for me, boss.")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in _FUNCS and not node.keywords:
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ValueError("I can only do arithmetic with numbers and sqrt, abs, round, "
                     "pow, log, log10, floor, ceil, min or max.")


def calculate(expression: str) -> dict:
    original = (expression or "").strip().rstrip("=").strip()
    if not original or len(original) > 300:
        raise ValueError("Give me a short maths expression, like (1200+350)/3.")
    # Try as written first (keeps min(1,2) / round(x,2) commas); only if that fails,
    # retry with thousand separators removed (1,000 + 2).
    stripped = re.sub(r"(?<=\d),(?=\d)", "", original)
    text, result = original, None
    for candidate in dict.fromkeys((original, stripped)):
        try:
            result = _eval(ast.parse(candidate, mode="eval"))
            text = candidate
            break
        except ZeroDivisionError:
            raise ValueError("That would divide by zero, boss.") from None
        except (SyntaxError, ValueError, OverflowError, TypeError):
            continue
    else:
        raise ValueError(f"I couldn't calculate '{expression}'. Try something like (1200+350)/3, sqrt(144) or 2**10.") from None
    if isinstance(result, float) and result.is_integer():
        result = int(result)
    return {"expression": text, "result": result}


# ---------- unit conversion ----------
# unit -> (kind, factor to base) ; temperature handled specially.
_UNITS = {
    "mm": ("length", 0.001), "cm": ("length", 0.01), "m": ("length", 1.0),
    "km": ("length", 1000.0), "inch": ("length", 0.0254), "in": ("length", 0.0254),
    "ft": ("length", 0.3048), "foot": ("length", 0.3048), "feet": ("length", 0.3048),
    "yd": ("length", 0.9144), "yard": ("length", 0.9144), "mile": ("length", 1609.344),
    "g": ("weight", 1.0), "gram": ("weight", 1.0), "grams": ("weight", 1.0),
    "kg": ("weight", 1000.0), "lb": ("weight", 453.592), "lbs": ("weight", 453.592),
    "oz": ("weight", 28.3495), "tonne": ("weight", 1_000_000.0), "ton": ("weight", 907184.74),
    "ml": ("volume", 1.0), "l": ("volume", 1000.0), "litre": ("volume", 1000.0),
    "liter": ("volume", 1000.0), "gal": ("volume", 3785.41), "gallon": ("volume", 3785.41),
    "b": ("data", 1.0), "byte": ("data", 1.0), "bytes": ("data", 1.0),
    "kb": ("data", 1024.0), "mb": ("data", 1024.0 ** 2), "gb": ("data", 1024.0 ** 3),
    "tb": ("data", 1024.0 ** 4),
}
_TEMP = {"c", "°c", "celsius", "f", "°f", "fahrenheit", "k", "kelvin"}


def _temp_kind(unit: str) -> str | None:
    text = (unit or "").strip().lower()
    if text in ("c", "°c", "celsius"):
        return "c"
    if text in ("f", "°f", "fahrenheit"):
        return "f"
    if text in ("k", "kelvin"):
        return "k"
    return None


def convert_units(value: float, from_unit: str, to_unit: str) -> dict:
    try:
        amount = float(value)
    except (TypeError, ValueError):
        raise ValueError("The value must be a number.") from None
    src_t, dst_t = _temp_kind(from_unit), _temp_kind(to_unit)
    if src_t or dst_t:
        if not (src_t and dst_t):
            raise ValueError("Convert temperature to temperature, boss.")
        celsius = amount if src_t == "c" else (amount - 32.0) * 5.0 / 9.0 if src_t == "f" else amount - 273.15
        out = celsius if dst_t == "c" else celsius * 9.0 / 5.0 + 32.0 if dst_t == "f" else celsius + 273.15
        result = round(out, 4)
    else:
        def _unit(raw):
            text = (raw or "").strip().lower()
            for candidate in (text, text[:-1] if text.endswith("s") else "", text[:-2] if text.endswith("es") else ""):
                if candidate and candidate in _UNITS:
                    return _UNITS[candidate]
            return None

        src, dst = _unit(from_unit), _unit(to_unit)
        if not src or not dst:
            raise ValueError("I know length (mm cm m km inch ft yd mile), weight "
                             "(g kg lb oz tonne), volume (ml l gal) and data "
                             "(b kb mb gb tb), plus temperatures c/f/k.")
        if src[0] != dst[0]:
            raise ValueError(f"I can't convert {src[0]} to {dst[0]}.")
        result = round(amount * src[1] / dst[1], 6)
    if isinstance(result, float) and result.is_integer():
        result = int(result)
    return {"value": amount, "from": from_unit, "to": to_unit, "result": result}


# ---------- weather (Open-Meteo, free, no key) ----------
_WMO = {0: "clear sky", 1: "mostly clear", 2: "partly cloudy", 3: "overcast",
        45: "fog", 48: "fog", 51: "light drizzle", 53: "drizzle", 55: "drizzle",
        61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain",
        71: "light snow", 73: "snow", 75: "heavy snow", 80: "rain showers",
        81: "rain showers", 82: "violent rain showers", 95: "thunderstorm",
        96: "thunderstorm with hail", 99: "thunderstorm with hail"}


def get_weather(place: str) -> dict:
    place = (place or "").strip()
    if not place:
        raise ValueError("Which place's weather, boss? A city name is enough.")
    query = urllib.parse.urlencode({"name": place, "count": 1, "language": "en",
                                    "format": "json"})
    try:
        geo = json.loads(internet.http_get(
            f"https://geocoding-api.open-meteo.com/v1/search?{query}"))
        hit = (geo.get("results") or [None])[0]
        if not hit:
            raise ValueError(f"I couldn't find a place called {place}.")
        params = urllib.parse.urlencode({
            "latitude": hit["latitude"], "longitude": hit["longitude"],
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,"
                       "weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": "auto", "forecast_days": 3})
        data = json.loads(internet.http_get(
            f"https://api.open-meteo.com/v1/forecast?{params}"))
    except json.JSONDecodeError:
        raise internet.WebError("The weather service sent an unreadable answer.") from None
    current = data.get("current") or {}
    daily = data.get("daily") or {}
    def _at(key: str, i: int):
        values = daily.get(key) or []
        return values[i] if i < len(values) else None

    days = []
    for i, day in enumerate(daily.get("time") or []):
        days.append({
            "date": day,
            "max_c": _at("temperature_2m_max", i),
            "min_c": _at("temperature_2m_min", i),
            "rain_chance_pct": _at("precipitation_probability_max", i),
        })
    name = hit.get("name") or place
    if hit.get("country"):
        name = f"{name}, {hit['country']}"
    return {
        "place": name,
        "now_c": current.get("temperature_2m"),
        "feels_like_c": current.get("apparent_temperature"),
        "humidity_pct": current.get("relative_humidity_2m"),
        "wind_kmh": current.get("wind_speed_10m"),
        "conditions": _WMO.get(current.get("weather_code"), "unknown"),
        "next_days": days,
    }


# ---------- this device ----------
def _uptime_seconds() -> float | None:
    try:
        return float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, IndexError, ValueError):
        pass
    try:
        import ctypes
        return ctypes.windll.kernel32.GetTickCount64() / 1000.0  # type: ignore[attr-defined]
    except Exception:
        return None


def system_status() -> dict:
    info: dict = {
        "system": platform.system() or sys.platform,
        "release": platform.release(),
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "hostname": platform.node(),
    }
    try:
        usage = shutil.disk_usage(str(Path.home().anchor or Path.home()))
        info["disk"] = {"total_gb": round(usage.total / 1e9, 1),
                        "free_gb": round(usage.free / 1e9, 1),
                        "used_pct": round(100.0 * usage.used / usage.total, 1) if usage.total else None}
    except OSError:
        pass
    uptime = _uptime_seconds()
    if uptime is not None:
        info["uptime_hours"] = round(uptime / 3600.0, 1)
    return info


class Skills:
    """Namespace so App wires the stateless helpers the same way as other parts."""

    calculate = staticmethod(calculate)
    convert_units = staticmethod(convert_units)
    get_weather = staticmethod(get_weather)
    system_status = staticmethod(system_status)
