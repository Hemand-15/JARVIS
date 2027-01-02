"""Long-term knowledge JARVIS is taught, searchable memories, and a task book.

The old memory was a flat list injected whole into every prompt. This adds a
knowledge vault: titled, categorised entries the user teaches JARVIS ("teach
you: my project is ..."), recalled on demand with simple keyword ranking,
so JARVIS can know a lot without bloating every prompt. Standard library only.
"""
from __future__ import annotations

import re
from datetime import datetime

from .store import Store, stamp

CATEGORIES = ("general", "personal", "work", "study", "health", "finance",
              "people", "project", "preference")
PRIORITIES = ("low", "normal", "high", "urgent")
_STOP = {"the", "and", "for", "what", "when", "where", "who", "how", "about",
         "tell", "give", "show", "does", "did", "are", "you", "your", "me",
         "about", "this", "that", "with", "from", "have", "has"}


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
            if len(w) > 2 and w not in _STOP]


def _score(query_words: list[str], *fields: tuple[str, int]) -> int:
    total = 0
    for text, weight in fields:
        lowered = (text or "").lower()
        for word in query_words:
            total += weight * lowered.count(word)
    return total


def _find_id(rows: list[dict], ref, field: str, kind: str) -> dict:
    text = str(ref).strip().lower()
    if text.isdigit():
        for row in rows:
            if row["id"] == int(text):
                return row
    exact = [r for r in rows if str(r[field]).lower() == text]
    matches = exact or [r for r in rows if text and text in str(r[field]).lower()]
    if len(matches) == 1:
        return matches[0]
    names = ", ".join(f"{r['id']}: {r[field]}" for r in (matches or rows)) or "none"
    problem = "More than one matches" if matches else f"I can't find that {kind}"
    raise ValueError(f"{problem} '{ref}'. {kind.title()}s: {names}")


class KnowledgeVault:
    """Facts and notes JARVIS has been taught, kept in SQLite."""

    def __init__(self, store: Store, now=datetime.now):
        self.store, self.now = store, now

    def learn(self, title: str, content: str, category: str = "general",
              tags: str = "") -> dict:
        title = (title or "").strip()[:120]
        content = (content or "").strip()[:4000]
        category = (category or "general").strip().lower()
        if category not in CATEGORIES:
            category = "general"
        if not title:
            title = content.splitlines()[0][:120] if content else ""
        if not title or not content:
            raise ValueError("Teach me a title and what to learn, boss.")
        existing = self.store.one(
            "SELECT * FROM knowledge WHERE lower(title)=lower(?)", (title,))
        moment = stamp(self.now())
        if existing:
            self.store.execute(
                "UPDATE knowledge SET category=?,content=?,tags=?,updated=? WHERE id=?",
                (category, content, (tags or "")[:200], moment, existing["id"]))
            return {"id": existing["id"], "title": title, "category": category,
                    "updated": True}
        kid = self.store.insert(
            "INSERT INTO knowledge(title,category,content,tags,created,updated)"
            " VALUES(?,?,?,?,?,?)",
            (title, category, content, (tags or "")[:200], moment, moment))
        return {"id": kid, "title": title, "category": category, "updated": False}

    def learn_fact(self, fact: str, category: str = "personal") -> dict:
        fact = (fact or "").strip()
        if not fact:
            raise ValueError("What should I learn?")
        return self.learn(fact[:80], fact, category)

    def recall(self, query: str = "", category: str = "", limit: int = 8) -> list[dict]:
        limit = max(1, min(int(limit or 8), 25))
        sql, args = "SELECT * FROM knowledge", []
        if category:
            sql += " WHERE lower(category)=lower(?)"
            args.append(category)
        rows = self.store.query(sql, tuple(args))
        words = _words(query)
        if not words:
            return sorted(rows, key=lambda r: r["updated"], reverse=True)[:limit]
        ranked = []
        for row in rows:
            score = _score(words, (row["title"], 3), (row.get("tags", ""), 2),
                           (row["category"], 2), (row["content"], 1))
            if score:
                ranked.append({**row, "score": score})
        return sorted(ranked, key=lambda r: r["score"], reverse=True)[:limit]

    def list_entries(self, category: str = "", limit: int = 50) -> list[dict]:
        limit = max(1, min(int(limit or 50), 200))
        if category:
            return self.store.query(
                "SELECT * FROM knowledge WHERE lower(category)=lower(?)"
                " ORDER BY updated DESC LIMIT ?", (category, limit))
        return self.store.query(
            "SELECT * FROM knowledge ORDER BY updated DESC LIMIT ?", (limit,))

    def forget(self, ref) -> dict:
        # Search the whole vault, not just the newest page list_entries() returns.
        entry = _find_id(self.store.query("SELECT * FROM knowledge ORDER BY updated DESC"),
                         ref, "title", "knowledge entry")
        self.store.execute("DELETE FROM knowledge WHERE id=?", (entry["id"],))
        return {"forgotten": entry["title"]}

    def search_memories(self, query: str = "", limit: int = 8) -> list[dict]:
        """Keyword search over the older flat memories table."""
        limit = max(1, min(int(limit or 8), 25))
        rows = self.store.query("SELECT * FROM memories ORDER BY id DESC LIMIT 500")
        words = _words(query)
        if not words:
            return rows[:limit]
        ranked = [{**r, "score": s} for r in rows
                  if (s := _score(words, (r["text"], 1)))]
        return sorted(ranked, key=lambda r: r["score"], reverse=True)[:limit]

    def profile(self) -> dict:
        counts = {r["category"]: r["n"] for r in self.store.query(
            "SELECT category, COUNT(*) AS n FROM knowledge GROUP BY category")}
        recent = self.store.query(
            "SELECT title,category,updated FROM knowledge ORDER BY updated DESC LIMIT 10")
        return {"knowledge_count": sum(counts.values()), "by_category": counts,
                "recent": recent}


class TaskBook:
    """A to-do list with due dates and priorities (separate from routines)."""

    def __init__(self, store: Store, now=datetime.now):
        self.store, self.now = store, now

    def _due(self, value) -> str | None:
        if value in (None, ""):
            return None
        text = str(value).strip()[:10]
        try:
            return datetime.fromisoformat(text).date().isoformat()
        except ValueError:
            raise ValueError("Due date should look like 2027-01-05.") from None

    def add(self, title: str, notes: str = "", due: str | None = None,
            priority: str = "normal") -> dict:
        title = (title or "").strip()[:200]
        priority = (priority or "normal").strip().lower()
        if not title:
            raise ValueError("The task needs a title.")
        if priority not in PRIORITIES:
            priority = "normal"
        tid = self.store.insert(
            "INSERT INTO tasks(title,notes,due,priority,created) VALUES(?,?,?,?,?)",
            (title, (notes or "")[:1000], self._due(due), priority, stamp(self.now())))
        return {"id": tid, "title": title, "due": self._due(due), "priority": priority}

    def _rows(self, status: str) -> list[dict]:
        rank = "CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1" \
               " WHEN 'normal' THEN 2 ELSE 3 END"
        if status == "all":
            return self.store.query(
                f"SELECT * FROM tasks ORDER BY status, due IS NULL, due, {rank}, id")
        return self.store.query(
            f"SELECT * FROM tasks WHERE status=? ORDER BY due IS NULL, due, {rank}, id",
            (status,))

    def list_tasks(self, status: str = "open") -> dict:
        status = (status or "open").strip().lower()
        if status == "overdue":
            rows = [r for r in self._rows("open")
                    if r["due"] and r["due"] < self.now().date().isoformat()]
            return {"tasks": rows, "overdue": rows,
                    "open_count": len(self._rows("open")), "overdue_count": len(rows)}
        if status not in ("open", "done", "all"):
            status = "open"
        rows = self._rows(status)
        today = self.now().date().isoformat()
        return {"tasks": rows,
                "open_count": len(self._rows("open")),
                "overdue_count": sum(1 for r in self._rows("open")
                                     if r["due"] and r["due"] < today)}

    def complete(self, ref) -> dict:
        task = _find_id(self._rows("all"), ref, "title", "task")
        self.store.execute(
            "UPDATE tasks SET status='done',completed=? WHERE id=?",
            (stamp(self.now()), task["id"]))
        return {"completed": task["title"]}

    def delete(self, ref) -> dict:
        task = _find_id(self._rows("all"), ref, "title", "task")
        self.store.execute("DELETE FROM tasks WHERE id=?", (task["id"],))
        return {"deleted": task["title"]}
