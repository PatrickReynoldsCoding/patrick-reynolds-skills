#!/usr/bin/env python3
"""Hooks that keep the session brain page up to date without Claude having to remember.

  brain_hooks.py started     PostToolUse (Bash|Agent): a background command or agent goes into "Waiting on"
  brain_hooks.py check-done  Stop and SubagentStop: a waiting job missing from the running background tasks has
                             finished; it moves to "Results", for Claude and Patrick to look at
  brain_hooks.py prompt      UserPromptSubmit: tells Claude what Patrick ticked, dismissed or noted on the page
  brain_hooks.py log         any event: appends the payload's keys to hook_payloads.log (prompts are not logged)

The hooks fire in every session, and for a subagent's own tool calls too (those payloads carry an agent_id): only the
main session's own background jobs go on its page. A hook never fails the session: errors go to hook_errors.log.
"""

import json
import os
import sys
import traceback
from datetime import datetime
from typing import Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from brain_store import OPEN, new_item, now_iso, read_brain, brain_path, update_brain  # noqa: E402

FOLDER = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(FOLDER, "hook_payloads.log")
ERROR_LOG_PATH = os.path.join(FOLDER, "hook_errors.log")

JOB_KIND_BY_TOOL = {"Bash": "Background command", "Agent": "Agent"}
MAX_CHANGES_TOLD = 10


def started(payload: Dict) -> None:
    tool_input = payload.get("tool_input") or {}
    tool_response = payload.get("tool_response") or {}
    is_subagents_own_call = payload.get("agent_id") is not None
    if is_subagents_own_call or tool_input.get("run_in_background") is not True or not isinstance(tool_response, dict):
        return
    job_id = tool_response.get("backgroundTaskId") or tool_response.get("agentId")
    if job_id is None:
        return
    description = tool_input.get("description") or tool_response.get("description") or "no description"
    item = new_item("waiting", f"{JOB_KIND_BY_TOOL[payload['tool_name']]}: {description}", [], added_by="hook")
    item["job_id"] = job_id
    update_brain(payload["session_id"], lambda brain: brain["items"].append(item))


def check_done(payload: Dict) -> None:
    if "background_tasks" not in payload or not os.path.exists(brain_path(payload["session_id"])):
        return
    running_job_ids = set()
    for task in payload["background_tasks"] or []:
        if task.get("status") == "running":
            running_job_ids.add(task.get("id"))

    def change(brain: Dict) -> None:
        for item in brain["items"]:
            is_waiting_job = item.get("job_id") is not None and item["section"] == "waiting" and item["status"] == OPEN
            if is_waiting_job and item["job_id"] not in running_job_ids:
                item["section"] = "results"
                item.setdefault("details", []).append(f"Finished {datetime.now().strftime('%H:%M')}")
                item["updated"] = now_iso()

    update_brain(payload["session_id"], change)


def _describe_change(change: Dict) -> str:
    item_text = f'"{change["item_text"]}"' if change.get("item_text") else ""
    if change["kind"] == "tick":
        return f"ticked off {item_text}"
    if change["kind"] == "untick":
        return f"put back {item_text} (not done)"
    if change["kind"] == "dismiss":
        return f"dismissed {item_text} (not needed)"
    if change["kind"] == "reorder":
        return f"put the Juggling queue in this order: {change['text']}"
    if change["item_id"] is None:
        return f'left you a note: "{change["text"]}"'
    return f'noted on {item_text}: "{change["text"]}"'


def prompt(payload: Dict) -> None:
    session_id = payload["session_id"]
    if not os.path.exists(brain_path(session_id)):
        return
    unseen: List[Dict] = [change for change in read_brain(session_id)["changes_from_patrick"] if not change["seen_by_claude"]]
    if len(unseen) == 0:
        return

    def mark_seen(brain: Dict) -> None:
        for change in brain["changes_from_patrick"]:
            change["seen_by_claude"] = True

    update_brain(session_id, mark_seen)
    lines = [f"- Patrick {_describe_change(change)}" for change in unseen[-MAX_CHANGES_TOLD:]]
    context = (
        "On the session brain page (~/.claude/brain), since your last reply:\n"
        + "\n".join(lines)
        + "\nTake these into account. They are Patrick's own changes; his answers to questions still come in his message."
    )
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": context}}))


def log_payload(payload: Dict) -> None:
    summary = {
        "at": datetime.now().isoformat(timespec="seconds"),
        "event": payload.get("hook_event_name"),
        "keys": sorted(payload),
        "tool_name": payload.get("tool_name"),
        "run_in_background": (payload.get("tool_input") or {}).get("run_in_background"),
        "agent_id": payload.get("agent_id"),
        "background_tasks": payload.get("background_tasks"),
    }
    with open(LOG_PATH, "a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(summary, ensure_ascii=False) + "\n")


HOOK_BY_NAME = {"started": started, "check-done": check_done, "prompt": prompt, "log": log_payload}


def main() -> None:
    raw_text = sys.stdin.read()
    payload: Optional[Dict] = json.loads(raw_text) if len(raw_text.strip()) > 0 else None
    if payload is None or not payload.get("session_id"):
        return
    HOOK_BY_NAME[sys.argv[1]](payload)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        with open(ERROR_LOG_PATH, "a", encoding="utf-8") as error_log:
            error_log.write(f"{datetime.now().isoformat(timespec='seconds')} {sys.argv[1:]}\n{traceback.format_exc()}\n")
