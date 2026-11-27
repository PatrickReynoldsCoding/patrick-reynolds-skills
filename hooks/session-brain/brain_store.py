"""The session brain's data: one JSON file per Claude session, next to the session's other notes.

Claude adds and closes items with brain.py; the page (brain_server.py) shows them and records Patrick's ticks and notes.
Every change goes through update_brain, which holds a file lock, so the two never overwrite each other.
"""

import fcntl
import json
import os
import secrets
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Callable, Dict, Iterator, List, Optional

SESSION_NOTES_FOLDER = os.path.expanduser("~/.claude/notes/sessions")

# In the page's order. "done" holds what was finished, shown faded under "Done today". Things to check are a "Check"
# group in juggling.
SECTIONS = ["now", "juggling", "waiting", "results", "promised", "consider", "done"]
CHECK_GROUP = "Check"

SECTION_TITLE_BY_NAME = {
    "now": "Now",
    "juggling": "Juggling",
    "waiting": "Waiting on",
    "results": "Results",
    "promised": "I promised",
    "consider": "Consider",
    "done": "Done today",
}

OPEN = "open"
DONE = "done"
DISMISSED = "dismissed"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def brain_path(session_id: str) -> str:
    return os.path.join(SESSION_NOTES_FOLDER, f"{session_id}.brain.json")


def empty_brain(session_id: str) -> Dict:
    return {"session_id": session_id, "items": [], "notes": [], "changes_from_patrick": []}


def read_brain(session_id: str) -> Dict:
    path = brain_path(session_id)
    if not os.path.exists(path):
        return empty_brain(session_id)
    with open(path, encoding="utf-8") as brain_file:
        return json.load(brain_file)


@contextmanager
def _locked(session_id: str) -> Iterator[None]:
    os.makedirs(SESSION_NOTES_FOLDER, exist_ok=True)
    with open(brain_path(session_id) + ".lock", "w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def update_brain(session_id: str, change: Callable[[Dict], None]) -> Dict:
    """Reads the brain, applies change to it, and writes it back whole, under the lock."""
    with _locked(session_id):
        brain = read_brain(session_id)
        change(brain)
        temporary_path = brain_path(session_id) + ".tmp"
        with open(temporary_path, "w", encoding="utf-8") as temporary_file:
            json.dump(brain, temporary_file, ensure_ascii=False, indent=2)
        os.replace(temporary_path, brain_path(session_id))
        return brain


def find_item(brain: Dict, item_id: str) -> Dict:
    for item in brain["items"]:
        if item["id"] == item_id:
            return item
    raise KeyError(f"no item {item_id} in session {brain['session_id']}")


def new_item(
    section: str,
    text: str,
    links: List[Dict[str, str]],
    added_by: str,
    details: Optional[List[str]] = None,
    parent: Optional[str] = None,
    is_group: bool = False,
) -> Dict:
    """An item, or a group (is_group) whose items name it as their parent. details are the lines shown when the item
    is opened on the page."""
    if section not in SECTIONS:
        raise ValueError(f"unknown section {section}: one of {', '.join(SECTIONS)}")
    created = now_iso()
    return {
        "id": secrets.token_hex(3),
        "section": section,
        "text": text,
        "links": links,
        "details": details or [],
        "parent": parent,
        "is_group": is_group,
        "status": OPEN,
        "created": created,
        "updated": created,
        "notes": [],
        "added_by": added_by,
    }


def next_position(brain: Dict, section: str) -> int:
    """Juggling is a queue in Patrick's order: a new item goes last."""
    positions = [item.get("position", 0) for item in brain["items"]
                 if item["section"] == section and item.get("parent") is None and item["status"] == OPEN]
    return max(positions, default=0) + 1


def open_group(brain: Dict, section: str, name: str) -> Optional[Dict]:
    for item in brain["items"]:
        if item.get("is_group") and item["section"] == section and item["text"] == name and item["status"] == OPEN:
            return item
    return None


def record_change_from_patrick(brain: Dict, kind: str, item: Optional[Dict], text: str) -> None:
    """Kept until Claude has seen it, so the next reply can take Patrick's ticks and notes into account."""
    brain["changes_from_patrick"].append(
        {
            "at": now_iso(),
            "kind": kind,
            "item_id": item["id"] if item is not None else None,
            "item_text": item["text"] if item is not None else None,
            "text": text,
            "seen_by_claude": False,
        }
    )
