"""Offline mode: core JARVIS commands that need no Gemini key and no internet.

JARVIS's own skills (tasks, reminders, routines, knowledge, files, maths,
briefing) are local code, so they can run from simple typed commands even
with the network down. Anything that needs the cloud brain, the web, voice
transcription or markets honestly says so instead of pretending.
"""
from __future__ import annotations

import re

from .computer import LaunchError
from .files import FileError

HELP = ("Offline, boss, I can still do these without any key or internet:\n"
        "- time and date, calculate sums, convert units (for example: convert 5 km to miles)\n"
        "- add, list and complete tasks; set and list reminders; show and mark routines\n"
        "- remember facts, teach me knowledge, recall what you taught me, what do you know about me\n"
        "- morning briefing (your routines, reminders and tasks), system status\n"
        "- set a timer for 5 minutes, or start my own pomodoro timer (my timer, not your phone clock)\n"
        "- find files, list Downloads/Documents/Desktop/Pictures, open apps and websites\n"
        "- lock my computer\n"
        "Chatting, web search, news, weather, markets, voice and pictures need the internet "
        "and my Gemini key. Set JARVIS_OFFLINE=1 in .env to force this offline mode always.")

START = "I am JARVIS, boss - your personal assistant. Offline right now, but my core skills still work. Say help to see them."


def _text(message: str) -> str:
    text = (message or "").strip()
    text = re.sub(r"^(please\s+)+(jarvis\s*,?\s*)?", "", text, flags=re.I)
    text = re.sub(r"^jarvis\s*,?\s*", "", text, flags=re.I)
    return text.strip().rstrip(".!?").strip() if not re.search(r"\d{4}-\d{2}-\d{2}", text) else text.strip()


def _join(items, empty: str) -> str:
    return ", ".join(items) if items else empty


def _pomodoro_text(data: dict) -> str:
    if not data.get("active"):
        return data.get("message") or "No Pomodoro is running, boss."
    label = f" for {data['label']}" if data.get("label") else ""
    return (f"Pomodoro {data['status']}, boss: {data['phase']} cycle {data['cycle']} of {data['cycles']}"
            f"{label}, {data['remaining']} left.")


def offline_command(app, message: str) -> str | None:
    """Runs a local command if the message matches one, else None (caller falls back)."""
    text = _text(message)
    low = text.lower()
    try:
        return _dispatch(app, text, low)
    except (LaunchError, FileError) as error:
        return str(error)
    except ValueError as error:
        return str(error)


def _dispatch(app, text: str, low: str) -> str | None:
    # ----- help / identity -----
    if re.fullmatch(r"(help|offline help|what can you do.*)", low):
        return HELP
    if re.search(r"\b(who are you|your name)\b", low):
        return START

    # ----- honest offline limits for cloud-only asks -----
    if re.search(r"\b(weather|forecast|rain tomorrow)\b", low):
        return "Weather needs the internet, boss, and I am offline right now. My desk clock says " \
               + app.now().strftime("%A %d %B at %I:%M %p") + "."
    if re.search(r"\b(news|headlines|search (the )?web|google|stock|shares?|market)\b", low):
        return "That needs the internet, boss, and I am offline right now. I can still manage your tasks, reminders, routines, files and knowledge below - say help."

    # ----- JARVIS's own Pomodoro (before "start ..." is read as opening an app) -----
    if re.search(r"\bpomodoro\b", low):
        if re.search(r"\bpause\b", low):
            return _pomodoro_text(app.pomodoro.pause())
        if re.search(r"\bresume\b", low):
            return _pomodoro_text(app.pomodoro.resume())
        if re.search(r"\b(stop|cancel)\b", low):
            app.pomodoro.stop()
            return "Pomodoro stopped, boss."
        slash = re.search(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)", low)
        mins = re.search(r"(\d+(?:\.\d+)?)\s*(?:minutes?|mins?)\b", low)
        break_mins = re.search(r"break\s*(?:of\s*)?(\d+(?:\.\d+)?)", low)
        cycle_m = re.search(r"(\d+)\s*cycles?\b", low)
        if re.search(r"\bstart\b", low) or slash or mins:
            focus = float(slash.group(1)) if slash else float(mins.group(1)) if mins else 25
            rest = float(slash.group(2)) if slash else float(break_mins.group(1)) if break_mins else 5
            cycles = int(cycle_m.group(1)) if cycle_m else 4
            label_m = re.search(r"\b(?:for|on)\s+(.+)$", low)
            label = label_m.group(1).strip() if label_m and not label_m.group(1)[0].isdigit() else ""
            data = app.pomodoro.start(label=label, focus_minutes=focus, break_minutes=rest, cycles=cycles)
            return (f"Pomodoro started, boss: {focus:g} minute focus" + (f" for {label}," if label else ",")
                    + f" {rest:g} minute breaks, {cycles} cycles. {_pomodoro_text(data)} "
                      "I will notify you myself at each phase end.")
        return _pomodoro_text(app.pomodoro.status())

    # ----- plain one-shot timer ("set a timer for 5 minutes") -----
    if re.search(r"\btimer\b", low) and re.search(r"\b(set|start|make)\b|^timer\b", low):
        found = re.search(r"(\d+(?:\.\d+)?)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)\b", low)
        if found:
            value, unit = float(found.group(1)), found.group(2)
            minutes = value / 60 if unit.startswith("sec") else value * 60 if unit.startswith(("hour", "hr")) else value
            data = app.pomodoro.set_timer(minutes)
            return (f"Timer set, boss, for {value:g} {unit}. {_pomodoro_text(data)} "
                    "I will alert you myself when it finishes.")

    # ----- lock / open (same behaviour as the no-key path) -----
    if re.search(r"\bunlock\b", low):
        return "I can't unlock devices, boss. I can lock this computer if you say lock my computer."
    if re.fullmatch(r"lock( (my|the|this))?( (computer|screen|pc|laptop|device))?", low):
        app.computer.lock()
        return "Locking it now, boss."
    found = re.fullmatch(r"(open|launch|start) (.+?)(?:,? and (search(?: for)?|play) (.+))?", low)
    if found:
        result = app.computer.open(found[2].strip(), found[4].strip() if found[4] else None)
        return result.get("note") or f"Opening {result['opened']}, boss."

    # ----- time / date -----
    if re.search(r"\b(what.*(time|date)|current (time|date)|time now|date today)\b", low):
        return "It is " + app.now().strftime("%A %d %B %Y at %I:%M %p") + ", boss."

    # ----- maths and conversions -----
    calc = re.match(r"(?:calculate|compute|solve)\s+(.+)$", low)
    if not calc:
        calc = re.match(r"what is\s+([0-9][0-9+\-*/(). %x]*[0-9)])\s*$", low)
    if calc:
        expr = str(calc.group(1)).strip()
        if re.search(r"\d", expr) and re.search(r"[+\-*/^%]", expr):
            expr = re.sub(r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)", r"(\1/100)*(\2)", expr)
            out = app.skills.calculate(expr.replace("^", "**").replace(" x ", "*"))
            return f"That comes to {out['result']}, boss."
        return None
    conv = re.match(r"(convert\s+)?(-?\d+(?:\.\d+)?)\s*([a-z°]+)\s+(to|in)\s+([a-z°]+)$", low)
    if conv:
        out = app.skills.convert_units(float(conv.group(2)), conv.group(3), conv.group(5))
        return f"{out['value']:g} {conv.group(3)} is {out['result']} {conv.group(5)}, boss."

    # ----- tasks -----
    if re.fullmatch(r"(list|show)( me)? (my )?tasks|my tasks|overdue tasks", low):
        data = app.tasks.list_tasks("overdue" if "overdue" in low else "open")
        rows = data["tasks"]
        if not rows:
            return "No open tasks, boss. All clear."
        lines = [f"{t['id']}: {t['title']}" + (f" (due {t['due']}, {t['priority']})" if t["due"] or t["priority"] != "normal" else "") for t in rows]
        return ("Overdue tasks:\n" if "overdue" in low else "Your open tasks:\n") + "\n".join(lines)
    task = re.match(r"(add|create|new) task\s+(.+)$", low)
    if task:
        body = task.group(2).strip()
        due = None
        dated = re.search(r"\s+(by|due|on)\s+(\d{4}-\d{2}-\d{2})\s*$", body)
        if dated:
            due, body = dated.group(2), body[:dated.start()].strip()
        priority = "normal"
        for word in ("urgent", "high", "low"):
            if body.startswith(word + " "):
                priority, body = word, body[len(word) + 1:].strip()
                break
        out = app.tasks.add(body, due=due, priority=priority)
        return f"Task added, boss" + (f", due {out['due']}" if out["due"] else "") + "."
    done = re.match(r"(?:complete|done|finish)(?: task)?\s+(.+)$", low)
    if not done:
        done2 = re.match(r"task\s+(.+)\s+(?:done|complete)$", low)
        if done2:
            return f"Done, boss: {app.tasks.complete(done2.group(1).strip())['completed']} is ticked off."
    if done:
        return f"Done, boss: {app.tasks.complete(done.group(1).strip())['completed']} is ticked off."
    delete = re.match(r"(delete|remove) task\s+(.+)$", low)
    if delete:
        return f"Deleted, boss: {app.tasks.delete(delete.group(2).strip())['deleted']}."

    # ----- reminders and routines -----
    if re.fullmatch(r"(list|show)( me)? reminders|my reminders", low):
        rows = app.planner.reminders()
        return "No upcoming reminders, boss." if not rows else \
            "Upcoming reminders:\n" + "\n".join(f"{r['id']}: {r['text']} at {r['due'][:16].replace('T', ' ')}" for r in rows[:10])
    remind = re.match(r"remind me( to)?\s+(.+?)\s+in\s+(\d+)\s+(minutes?|hours?)$", low)
    if remind:
        minutes = int(remind.group(3)) * (60 if remind.group(4).startswith("hour") else 1)
        out = app.planner.add_reminder(remind.group(2).strip(), in_minutes=minutes)
        return f"I will remind you, boss: {out['spoken_time']}."
    remind = re.match(r"remind me( to)?\s+(.+?)\s+(at|on|tomorrow)\s+(.+)$", low)
    if remind:
        when = remind.group(4) if remind.group(3) in ("at", "on") else f"{remind.group(3)} {remind.group(4)}"
        out = app.planner.add_reminder(remind.group(2).strip(), at=when)
        return f"I will remind you, boss: {out['spoken_time']}."
    delete = re.match(r"(delete|remove) reminder\s+(.+)$", low)
    if delete:
        return f"Deleted, boss: {app.planner.delete_reminder(delete.group(2).strip())['deleted']}."
    if re.fullmatch(r"(list|show)( me)? routines|my routines|today'?s routines", low):
        rows = app.planner.today()
        return "No routines today, boss." if not rows else "Today's routines:\n" + "\n".join(
            f"{'Done' if r['done'] else 'Pending'}: {r['name']}" + (f" at {r['time']}" if r["time"] else "") + f" (streak {r['streak']})" for r in rows)
    mark = re.match(r"mark\s+(.+?)\s+(?:done|complete)$", low) or re.match(r"(?:done|complete)\s+routine\s+(.+)$", low)
    if mark:
        name = mark.group(1).strip()
        return f"Well done, boss: {app.planner.mark_routine(name, True)['name']} is marked done."
    routine = re.match(r"add routine\s+(.+?)(?:\s+at\s+(\d{1,2}(:\d{2})?\s*(am|pm)?))?$", low)
    if routine:
        out = app.planner.add_routine(routine.group(1).strip(), routine.group(2))
        return f"Routine added, boss: {out['name']}" + (f" at {out['time']}" if out["time"] else "") + "."

    # ----- memory and taught knowledge -----
    profile = bool(re.search(r"what do you (know|remember) about me", low))
    if profile:
        data = app.user_profile()
        known = data["knowledge"]
        return (f"I know {known['knowledge_count']} taught things"
                + (f" ({', '.join(f'{k}: {v}' for k, v in known['by_category'].items())})" if known["by_category"] else "")
                + f" and remember {len(data['memories'])} facts, boss. "
                + ("Recent: " + _join([r["title"] for r in known["recent"][:5]], "nothing yet") + "." if known["recent"] else "Teach me with: teach you ..."))
    recall = re.match(r"(?:recall|what do you remember|search (?:your )?(?:memory|knowledge)|remind me what)(?: about)?\s*(.+)?$", low)
    if recall and (recall.group(1) or "remind me what" in low):
        query = (recall.group(1) or "").strip()
        rows = app.knowledge.recall(query) if query else app.knowledge.list_entries(limit=10)
        memory_rows = app.knowledge.search_memories(query) if query else app.memories()
        if not rows and not memory_rows:
            return "I do not know that yet, boss. Teach me with: teach you ..." if query else "I have nothing stored yet, boss."
        lines = [f"{r['title']}: {r['content'][:160]}" for r in rows]
        lines += [m["text"] for m in memory_rows[:5]]
        return "Here is what I have, boss:\n" + "\n".join(lines)
    teach = re.match(r"(?:teach you(?: that)?|learn(?: that)?|remember that)\s+(.+)$", low)
    if teach:
        fact = teach.group(1).strip()
        out = app.knowledge.learn_fact(fact)
        return f"Learned, boss: {out['title']}."
    remember = re.match(r"remember\s+(.+)$", low)
    if remember:
        app.remember(remember.group(1).strip())
        return "Remembered, boss."
    forget = re.match(r"forget\s+(memory\s+)?(.+)$", low)
    if forget:
        ref = forget.group(2).strip()
        if forget.group(1) and ref.isdigit():
            app.store.execute("DELETE FROM memories WHERE id=?", (int(ref),))
            return f"Forgotten, boss: memory {ref}."
        return f"Forgotten, boss: {app.knowledge.forget(ref)['forgotten']}."

    # ----- briefing and device -----
    if re.search(r"\b(brief(ing| me)?|morning briefing|what do i need to know)\b", low):
        brief = app.morning_briefing("")
        lines = [f"{brief['greeting']}, boss. It is {brief['now']}."]
        if brief["today_routines"]:
            lines.append("Routines today: " + _join(
                [f"{r['name']} ({'done' if r['done'] else 'pending'})" for r in brief["today_routines"]], "none"))
        if brief["next_reminders"]:
            lines.append("Next reminders: " + _join([r["text"] for r in brief["next_reminders"][:3]], "none"))
        if brief["open_tasks"]:
            lines.append("Open tasks: " + _join([t["title"] for t in brief["open_tasks"][:5]], "none"))
        if brief["overdue_tasks"]:
            lines.append(f"You have {brief['overdue_tasks']} overdue task(s), boss.")
        return "\n".join(lines)
    if re.search(r"\b(system status|computer health|disk space|device status)\b", low):
        status = app.skills.system_status()
        disk = status.get("disk") or {}
        return (f"This device: {status.get('system')} {status.get('release')}, {status.get('cpu_count')} CPUs, "
                f"Python {status.get('python')}. Disk free: {disk.get('free_gb')} of {disk.get('total_gb')} GB.")

    # ----- files -----
    find = re.match(r"find(?: me)?(?: a)?\s+(?:files?|photos?|documents?)\s+(?:called|named|for)?\s*(.+)$", low)
    if find:
        rows = app.files.find(find.group(1).strip()).get("matches") or []
        names = [str(r.get("name") or r) for r in rows][:10]
        return ("I found: " + _join(names, "")) if names else f"I could not find {find.group(1).strip()} in the shared folders, boss."
    listing = re.match(r"list( (my|the))?\s*(downloads|documents|desktop|pictures|folders)?$", low)
    if listing:
        data = app.files.list_folder(listing.group(3) or None)
        items = data.get("items") or data.get("shared_folders") or []
        names = [str(r.get("name") or r) for r in items][:10]
        return "Here is what I found, boss:\n" + "\n".join(names) if names else "Nothing there, boss."
    return None
