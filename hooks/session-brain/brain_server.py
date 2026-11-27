"""Serves the session brain page on http://localhost:8765/ (this Mac only).

  GET  /                         the page
  GET  /api/sessions?older=1     Claude sessions: id, name, when last active (active ones only, unless older=1)
  GET  /api/brain?session=<id>   that session's items and notes
  GET  /api/cost?session=<id>    the session's cost at API prices, and the brain's estimated share (brain_cost.py)
  POST /api/action               {session, action: tick | untick | dismiss | note | general_note, item_id?, text?}

Run: python3 ~/.claude/brain/brain_server.py
"""

import glob
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from brain_cost import cost_of_session
from brain_store import DISMISSED, DONE, OPEN, find_item, now_iso, read_brain, record_change_from_patrick, update_brain

PORT = 8765
PAGE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "page.html")
MOCK_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mock.html")
TRANSCRIPTS_GLOB = os.path.expanduser("~/.claude/projects/*/*.jsonl")
# Claude Code writes one record per running session process: <pid>.json, with its sessionId and entrypoint.
RUNNING_SESSIONS_GLOB = os.path.expanduser("~/.claude/sessions/*.json")

OLDER_SESSIONS_SHOWN = 40
WHERE_BY_ENTRYPOINT = {"orca": "Orca", "cli": "terminal"}

# Claude Code writes a session's title into its transcript: the one it made up, and the one Patrick gave it (/rename).
_TITLE_LINE = re.compile(rb'"type":"(custom-title|ai-title)","(?:customTitle|aiTitle)":"((?:[^"\\]|\\.)*)"')


class TranscriptTitles:
    """Each transcript's latest title, read once and then only from where the last read stopped: transcripts grow to
    tens of megabytes, and the page asks every few seconds."""

    def __init__(self) -> None:
        self._read_up_to: Dict[str, int] = {}
        self._title_by_kind: Dict[str, Dict[str, str]] = {}

    def title(self, path: str) -> Optional[str]:
        size = os.path.getsize(path)
        start = self._read_up_to.get(path, 0)
        if size > start:
            with open(path, "rb") as transcript:
                transcript.seek(start)
                new_bytes = transcript.read()
            for match in _TITLE_LINE.finditer(new_bytes):
                kind, title = match.group(1).decode(), json.loads(b'"' + match.group(2) + b'"')
                self._title_by_kind.setdefault(path, {})[kind] = title
            self._read_up_to[path] = start + new_bytes.rfind(b"\n") + 1
        titles = self._title_by_kind.get(path, {})
        return titles.get("custom-title") or titles.get("ai-title")


TITLES = TranscriptTitles()


def _is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def running_sessions() -> Dict[str, str]:
    """The sessions whose Claude process is still running, each with where it runs (Orca or a terminal)."""
    where_by_session_id: Dict[str, str] = {}
    for path in glob.glob(RUNNING_SESSIONS_GLOB):
        try:
            with open(path, encoding="utf-8") as record_file:
                record = json.load(record_file)
        except (OSError, ValueError):
            continue
        if _is_running(int(record.get("pid", 0))):
            where_by_session_id[record["sessionId"]] = WHERE_BY_ENTRYPOINT.get(record.get("entrypoint"), record.get("entrypoint", ""))
    return where_by_session_id


def list_sessions(include_older: bool) -> List[Dict]:
    """The running sessions, most recently active first; with include_older, then the latest closed ones."""
    where_by_session_id = running_sessions()
    transcripts: List[Tuple[float, str]] = []
    for path in glob.glob(TRANSCRIPTS_GLOB):
        transcripts.append((os.path.getmtime(path), path))
    transcripts.sort(reverse=True)
    running, older = [], []
    for last_active, path in transcripts:
        session_id = os.path.basename(path)[: -len(".jsonl")]
        is_running = session_id in where_by_session_id
        if not is_running and (not include_older or len(older) >= OLDER_SESSIONS_SHOWN):
            continue
        session = {
            "id": session_id,
            "name": TITLES.title(path) or f"Untitled session {session_id[:8]}",
            "where": where_by_session_id.get(session_id, ""),
            "last_active": int(last_active),
            "active": is_running,
        }
        (running if is_running else older).append(session)
    return running + older


def _open_members(brain: Dict, group_id: str) -> List[Dict]:
    return [item for item in brain["items"] if item.get("parent") == group_id and item["status"] == OPEN]


def _reorder(brain: Dict, ordered_ids: List[str]) -> str:
    """The Juggling queue in the order Patrick dragged it to. Returns it as text for Claude: "1. …; 2. …"."""
    for position, item_id in enumerate(ordered_ids, start=1):
        find_item(brain, item_id)["position"] = position
    return "; ".join(f"{position}. {find_item(brain, item_id)['text']}" for position, item_id in enumerate(ordered_ids, start=1))


def apply_action(request: Dict) -> Dict:
    action, item_id, text = request["action"], request.get("item_id"), (request.get("text") or "").strip()

    def change(brain: Dict) -> None:
        if action == "general_note":
            brain["notes"].append({"text": text, "at": now_iso()})
            record_change_from_patrick(brain, "note", None, text)
            return
        if action == "reorder":
            record_change_from_patrick(brain, "reorder", None, _reorder(brain, request["ids"]))
            return
        item = find_item(brain, item_id)
        closed_together = [item] + (_open_members(brain, item_id) if item.get("is_group") else [])
        if action == "tick":
            for closed in closed_together:
                closed["status"], closed["section_before_done"], closed["section"] = DONE, closed["section"], "done"
                closed["updated"] = now_iso()
        elif action == "untick":
            item["status"], item["section"] = OPEN, item.pop("section_before_done", "juggling")
        elif action == "dismiss":
            for closed in closed_together:
                closed["status"], closed["updated"] = DISMISSED, now_iso()
        elif action == "note":
            item["notes"].append({"text": text, "at": now_iso()})
        else:
            raise ValueError(f"unknown action {action}")
        item["updated"] = now_iso()
        record_change_from_patrick(brain, action, item, text)

    return update_brain(request["session"], change)


class BrainHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path == "/":
            with open(PAGE_PATH, "rb") as page:
                self._send(200, page.read(), "text/html; charset=utf-8")
        elif url.path == "/mock" and os.path.exists(MOCK_PATH):
            with open(MOCK_PATH, "rb") as page:
                self._send(200, page.read(), "text/html; charset=utf-8")
        elif url.path == "/api/sessions":
            self._send_json(list_sessions(include_older=query.get("older") == ["1"]))
        elif url.path == "/api/cost" and "session" in query:
            self._send_json(cost_of_session(query["session"][0]))
        elif url.path == "/api/brain" and "session" in query:
            self._send_json(read_brain(query["session"][0]))
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/action":
            self._send(404, b"not found", "text/plain")
            return
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        try:
            self._send_json(apply_action(json.loads(body)))
        except (KeyError, ValueError) as error:
            self._send(400, str(error).encode(), "text/plain")

    def _send_json(self, value) -> None:
        self._send(200, json.dumps(value, ensure_ascii=False).encode(), "application/json")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *arguments) -> None:
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), BrainHandler).serve_forever()
