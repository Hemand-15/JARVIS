"""Recognising the wake phrase "Hey JARVIS"."""
import re

# Speech recognition sometimes hears "JARVIS" as jarvas / travis, so those count after "hey".
_WAKE = re.compile(
    r"^\W*(?:(?:hey|hi|hay|hello|ok|okay)[\s,.!-]*(?:jarvis|jarvas|jarvice|jarviz|travis)"
    r"|jarvis|(?:हे|हेलो|हाय)\s*(?:जार्विस|जारविस))(?![\w])[\s,.!?:-]*", re.IGNORECASE)


def split_wake(text: str) -> tuple[bool, str]:
    """Returns (was JARVIS called, the rest of the sentence)."""
    match = _WAKE.match(text or "")
    if not match:
        return False, (text or "").strip()
    return True, text[match.end():].strip()
