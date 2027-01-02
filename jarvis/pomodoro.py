"""JARVIS's own Pomodoro focus timer - it never touches the phone clock/alarm app.

The timer lives in JARVIS's database and is advanced by its own scheduler
tick (every few seconds while JARVIS runs), so a focus session keeps time
even if the chat is closed. Phase changes create a notification JARVIS
speaks/shows. Standard library only, like everything else here.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .store import Store, stamp


def _human(seconds: int) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} seconds"
    minutes, rest = divmod(seconds, 60)
    return f"{minutes} minutes" + (f" {rest} seconds" if rest else "")


class Pomodoro:
    def __init__(self, store: Store, now=datetime.now):
        self.store, self.now = store, now

    # ---------- helpers ----------
    def _active_row(self) -> dict | None:
        return self.store.one(
            "SELECT * FROM pomodoros WHERE status IN ('running','paused') ORDER BY id DESC LIMIT 1")

    def _describe(self, row: dict) -> dict:
        now = self.now()
        if row["status"] == "running" and row["deadline"]:
            remaining = int((datetime.fromisoformat(row["deadline"]) - now).total_seconds())
        elif row["status"] == "paused":
            remaining = int(row["remaining_seconds"] or 0)
        else:
            remaining = 0
        out = {
            "id": row["id"], "label": row["label"], "status": row["status"],
            "phase": row["phase"], "cycle": row["cycle"], "cycles": row["cycles"],
            "focus_minutes": row["focus_minutes"], "break_minutes": row["break_minutes"],
            "remaining_seconds": max(0, remaining),
            "remaining": _human(remaining),
            "deadline": row["deadline"],
        }
        return out

    def status(self) -> dict:
        self.tick()
        row = self._active_row()
        if row:
            return {"running": row["status"] == "running", "active": True, **self._describe(row)}
        last = self.store.one("SELECT * FROM pomodoros ORDER BY id DESC LIMIT 1")
        if last:
            return {"running": False, "active": False, **self._describe(last)}
        return {"running": False, "active": False,
                "message": "No Pomodoro started yet, boss. Say: start pomodoro."}

    # ---------- controls ----------
    def start(self, label: str = "", focus_minutes: float = 25,
              break_minutes: float = 5, cycles: int = 4) -> dict:
        self.tick()
        active = self._active_row()
        if active:
            info = self._describe(active)
            raise ValueError(
                f"A Pomodoro is already {active['status']}, boss: {info['phase']} cycle "
                f"{info['cycle']} of {info['cycles']} with {info['remaining']} left. "
                "Stop it first if you want a new one.")
        try:
            focus, rest, count = float(focus_minutes), float(break_minutes), int(cycles)
        except (TypeError, ValueError):
            raise ValueError("Pomodoro times must be numbers of minutes.") from None
        if not 0 < focus <= 480 or not 0 <= rest <= 120 or not 1 <= count <= 12:
            raise ValueError("Keep focus between 1 and 480 minutes, breaks up to 120, and 1 to 12 cycles.")
        now = self.now()
        pid = self.store.insert(
            "INSERT INTO pomodoros(label,focus_minutes,break_minutes,cycles,cycle,phase,status,"
            "deadline,created,updated) VALUES(?,?,?,?,?,'focus','running',?,?,?)",
            ((label or "").strip()[:120], focus, rest, count, 1,
             stamp(now + timedelta(minutes=focus)), stamp(now), stamp(now)))
        return self.status() | {"id": pid}

    def set_timer(self, minutes: float, label: str = "Timer") -> dict:
        """A plain one-shot countdown (not repeated Pomodoro cycles)."""
        try:
            value = float(minutes)
        except (TypeError, ValueError):
            raise ValueError("How many minutes should the timer be, boss?") from None
        if not 0 < value <= 24 * 60:
            raise ValueError("Keep a timer between a few seconds and 24 hours, boss.")
        return self.start(label=(label or "Timer").strip()[:120], focus_minutes=value,
                          break_minutes=0, cycles=1)

    def pause(self) -> dict:
        self.tick()
        row = self._active_row()
        if not row:
            raise ValueError("No Pomodoro is running to pause, boss.")
        if row["status"] == "paused":
            return {"running": False, "active": True, **self._describe(row)}
        remaining = max(0, int((datetime.fromisoformat(row["deadline"]) - self.now()).total_seconds()))
        self.store.execute(
            "UPDATE pomodoros SET status='paused',remaining_seconds=?,deadline=NULL,updated=? WHERE id=?",
            (remaining, stamp(self.now()), row["id"]))
        return self.status()

    def resume(self) -> dict:
        row = self._active_row()
        if not row:
            raise ValueError("No paused Pomodoro to resume, boss.")
        if row["status"] == "running":
            return self.status()
        remaining = int(row["remaining_seconds"] or 0)
        self.store.execute(
            "UPDATE pomodoros SET status='running',deadline=?,remaining_seconds=NULL,updated=? WHERE id=?",
            (stamp(self.now() + timedelta(seconds=remaining)), stamp(self.now()), row["id"]))
        return self.status()

    def stop(self) -> dict:
        row = self._active_row()
        if not row:
            raise ValueError("No Pomodoro is running to stop, boss.")
        self.store.execute(
            "UPDATE pomodoros SET status='cancelled',deadline=NULL,remaining_seconds=NULL,updated=? WHERE id=?",
            (stamp(self.now()), row["id"]))
        return self.status()

    # ---------- the tick: advance phases whose deadline has passed ----------
    def tick(self) -> int:
        """Advance due phases. Returns how many transitions happened."""
        transitions = 0
        for _ in range(100):  # catch up after time away, but never loop forever
            row = self._active_row()
            if not row or row["status"] != "running" or not row["deadline"]:
                break
            deadline = datetime.fromisoformat(row["deadline"])
            if deadline > self.now():
                break
            transitions += 1
            now = self.now()
            if row["phase"] == "focus":
                if row["cycle"] >= row["cycles"]:
                    self.store.execute(
                        "UPDATE pomodoros SET status='done',deadline=NULL,remaining_seconds=NULL,updated=? WHERE id=?",
                        (stamp(now), row["id"]))
                    if row["cycles"] == 1:
                        what = row["label"] or "Your timer"
                        self.store.notify(
                            "pomodoro", "Timer finished",
                            f"{what} is done, boss.",
                            f"Boss, your timer is finished: {what}.", now)
                    else:
                        self.store.notify(
                            "pomodoro", "Pomodoro complete",
                            f"All {row['cycles']} focus cycles are done, boss. Well done.",
                            f"Boss, Pomodoro complete. All {row['cycles']} cycles done.", now)
                    break
                if row["break_minutes"] and float(row["break_minutes"]) > 0:
                    self.store.execute(
                        "UPDATE pomodoros SET phase='break',deadline=?,updated=? WHERE id=?",
                        (stamp(deadline + timedelta(minutes=float(row["break_minutes"]))), stamp(now), row["id"]))
                    self.store.notify(
                        "pomodoro", "Focus complete - break time",
                        f"Cycle {row['cycle']} of {row['cycles']} done. Take a {row['break_minutes']:g} minute break, boss.",
                        f"Boss, focus complete. Take a {row['break_minutes']:g} minute break.", now)
                else:
                    self.store.execute(
                        "UPDATE pomodoros SET cycle=cycle+1,deadline=?,updated=? WHERE id=?",
                        (stamp(deadline + timedelta(minutes=float(row["focus_minutes"]))), stamp(now), row["id"]))
                    self.store.notify(
                        "pomodoro", "Focus complete",
                        f"Cycle {row['cycle']} done, boss. Straight into cycle {row['cycle'] + 1}.", None, now)
            else:  # break finished -> next focus cycle
                self.store.execute(
                    "UPDATE pomodoros SET phase='focus',cycle=cycle+1,deadline=?,updated=? WHERE id=?",
                    (stamp(deadline + timedelta(minutes=float(row["focus_minutes"]))), stamp(now), row["id"]))
                self.store.notify(
                    "pomodoro", "Break over - focus time",
                    f"Cycle {row['cycle'] + 1} of {row['cycles']} starts now, boss.",
                    f"Boss, break over. Focus cycle {row['cycle'] + 1} starts now.", now)
        return transitions
