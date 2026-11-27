"""Claude's command line for the session brain page.

  brain.py add <section> "<text>" [--detail "<line>"]... [--link <label> <url>]... [--group "<name>"]
                                  prints the new item's id. --group puts it in that group of the section, made if needed
                                  (e.g. --group Check in juggling, --group "PR reviews" in waiting)
  brain.py add check "<text>"     the same as: add juggling "<text>" --group Check
  brain.py detail <id> "<line>"   adds a line shown when the item is opened on the page
  brain.py order <id> <position>  moves a juggling item to that place in the queue (1 = next)
  brain.py done <id>              finished: moves it to Done today (a group: all its open items too)
  brain.py drop <id>              no longer relevant: hides it (a group: all its open items too)
  brain.py move <id> <section>
  brain.py edit <id> "<text>"
  brain.py list                   the open items, by section, groups with their items
  brain.py url                    the page for this session

Sections: now, juggling (a queue of decisions in the air, in Patrick's order), waiting, results, promised, consider.
The session is $CLAUDE_CODE_SESSION_ID, or --session <id>.
"""

import argparse
import os
import sys
from typing import Dict, List

from brain_store import (CHECK_GROUP, DISMISSED, DONE, OPEN, SECTION_TITLE_BY_NAME, SECTIONS, find_item, new_item,
                         next_position, now_iso, open_group, read_brain, update_brain)

PAGE_URL = "http://localhost:8765/"
SECTIONS_CLAUDE_ADDS_TO = [section for section in SECTIONS if section != "done"]


def _session_id(arguments: argparse.Namespace) -> str:
    session_id = arguments.session or os.environ.get("CLAUDE_CODE_SESSION_ID")
    if session_id is None:
        sys.exit("No session: pass --session <id>, or run inside Claude Code")
    return session_id


def _add(session_id: str, arguments: argparse.Namespace) -> None:
    section, group_name = arguments.section, arguments.group
    if section == "check":
        section, group_name = "juggling", CHECK_GROUP
    links = [{"label": label, "url": url} for label, url in arguments.link or []]
    item = new_item(section, arguments.text, links, added_by="claude", details=arguments.detail)

    def change(brain: Dict) -> None:
        if group_name is not None:
            group = open_group(brain, section, group_name)
            if group is None:
                group = new_item(section, group_name, [], added_by="claude", is_group=True)
                group["position"] = next_position(brain, section)
                brain["items"].append(group)
            group["updated"] = now_iso()
            item["parent"] = group["id"]
        else:
            item["position"] = next_position(brain, section)
        brain["items"].append(item)

    update_brain(session_id, change)
    print(item["id"])


def _members(brain: Dict, group_id: str) -> List[Dict]:
    return [item for item in brain["items"] if item.get("parent") == group_id and item["status"] == OPEN]


def _close(session_id: str, item_id: str, status: str) -> None:
    def change(brain: Dict) -> None:
        item = find_item(brain, item_id)
        for closed in [item] + (_members(brain, item_id) if item.get("is_group") else []):
            closed["status"] = status
            if status == DONE:
                closed["section_before_done"], closed["section"] = closed["section"], "done"
            closed["updated"] = now_iso()

    update_brain(session_id, change)


def _move(session_id: str, item_id: str, section: str) -> None:
    if section not in SECTIONS:
        sys.exit(f"unknown section {section}: one of {', '.join(SECTIONS)}")

    def change(brain: Dict) -> None:
        item = find_item(brain, item_id)
        for moved in [item] + (_members(brain, item_id) if item.get("is_group") else []):
            moved["status"], moved["section"], moved["updated"] = OPEN, section, now_iso()
        if item.get("parent") is not None:
            item["parent"] = None
        item["position"] = next_position(brain, section)

    update_brain(session_id, change)


def _order(session_id: str, item_id: str, position: int) -> None:
    def change(brain: Dict) -> None:
        item = find_item(brain, item_id)
        queue = sorted([other for other in brain["items"] if other["section"] == item["section"]
                        and other.get("parent") is None and other["status"] == OPEN and other["id"] != item_id],
                       key=lambda other: other.get("position", 0))
        queue.insert(max(0, position - 1), item)
        for index, queued in enumerate(queue, start=1):
            queued["position"] = index
        item["updated"] = now_iso()

    update_brain(session_id, change)


def _set_text(session_id: str, item_id: str, text: str, as_detail: bool) -> None:
    def change(brain: Dict) -> None:
        item = find_item(brain, item_id)
        if as_detail:
            item.setdefault("details", []).append(text)
        else:
            item["text"] = text
        item["updated"] = now_iso()

    update_brain(session_id, change)


def _list(session_id: str) -> None:
    brain = read_brain(session_id)
    for section in SECTIONS:
        top_level = [item for item in brain["items"] if item["section"] == section and item.get("parent") is None
                     and item["status"] != DISMISSED and (section == "done" or item["status"] == OPEN)]
        if len(top_level) == 0:
            continue
        print(f"{SECTION_TITLE_BY_NAME[section]}:")
        for item in sorted(top_level, key=lambda item: item.get("position", 0)):
            print(f"  {item['id']}  {item['text']}" + (" (group)" if item.get("is_group") else ""))
            for member in _members(brain, item["id"]):
                print(f"      {member['id']}  {member['text']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Add to and close items on the session brain page")
    parser.add_argument("--session")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add")
    add.add_argument("section", choices=SECTIONS_CLAUDE_ADDS_TO + ["check"])
    add.add_argument("text")
    add.add_argument("--detail", action="append")
    add.add_argument("--link", nargs=2, action="append", metavar=("LABEL", "URL"))
    add.add_argument("--group")
    for command in ("done", "drop"):
        commands.add_parser(command).add_argument("item_id")
    for command, second in (("move", "section"), ("edit", "text"), ("detail", "text"), ("order", "position")):
        sub = commands.add_parser(command)
        sub.add_argument("item_id")
        sub.add_argument(second, type=int if second == "position" else str)
    commands.add_parser("list")
    commands.add_parser("url")
    arguments = parser.parse_args()

    session_id = _session_id(arguments)
    if arguments.command == "add":
        _add(session_id, arguments)
    elif arguments.command in ("done", "drop"):
        _close(session_id, arguments.item_id, DONE if arguments.command == "done" else DISMISSED)
    elif arguments.command == "move":
        _move(session_id, arguments.item_id, arguments.section)
    elif arguments.command == "order":
        _order(session_id, arguments.item_id, arguments.position)
    elif arguments.command in ("edit", "detail"):
        _set_text(session_id, arguments.item_id, arguments.text, as_detail=arguments.command == "detail")
    elif arguments.command == "list":
        _list(session_id)
    elif arguments.command == "url":
        print(f"{PAGE_URL}#{session_id}")


if __name__ == "__main__":
    main()
