"""Claude's command line for the session brain page.

  brain.py add <section> "<text>" [--link <label> <url>]...   prints the new item's id
  brain.py done <id>              finished: moves it to Done today
  brain.py drop <id>              no longer relevant: hides it
  brain.py move <id> <section>
  brain.py edit <id> "<text>"
  brain.py list                   the open items, by section
  brain.py url                    the page for this session

Sections: now, juggling, waiting, check, promised, consider. The session is $CLAUDE_CODE_SESSION_ID, or --session <id>.
"""

import argparse
import os
import sys

from brain_store import DISMISSED, DONE, OPEN, SECTION_TITLE_BY_NAME, SECTIONS, find_item, new_item, now_iso, read_brain, update_brain

PAGE_URL = "http://localhost:8765/"


def _session_id(arguments: argparse.Namespace) -> str:
    session_id = arguments.session or os.environ.get("CLAUDE_CODE_SESSION_ID")
    if session_id is None:
        sys.exit("No session: pass --session <id>, or run inside Claude Code")
    return session_id


def _add(session_id: str, arguments: argparse.Namespace) -> None:
    links = [{"label": label, "url": url} for label, url in arguments.link or []]
    item = new_item(arguments.section, arguments.text, links, added_by="claude")
    update_brain(session_id, lambda brain: brain["items"].append(item))
    print(item["id"])


def _set_status(session_id: str, item_id: str, status: str, section: str) -> None:
    def change(brain):
        item = find_item(brain, item_id)
        item["status"] = status
        item["section"] = section
        item["updated"] = now_iso()

    update_brain(session_id, change)


def _move(session_id: str, item_id: str, section: str) -> None:
    if section not in SECTIONS:
        sys.exit(f"unknown section {section}: one of {', '.join(SECTIONS)}")
    _set_status(session_id, item_id, OPEN, section)


def _edit(session_id: str, item_id: str, text: str) -> None:
    def change(brain):
        item = find_item(brain, item_id)
        item["text"] = text
        item["updated"] = now_iso()

    update_brain(session_id, change)


def _list(session_id: str) -> None:
    brain = read_brain(session_id)
    for section in SECTIONS:
        items = [item for item in brain["items"] if item["section"] == section and item["status"] != DISMISSED]
        if len(items) == 0:
            continue
        print(f"{SECTION_TITLE_BY_NAME[section]}:")
        for item in items:
            print(f"  {item['id']}  {item['text']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Add to and close items on the session brain page")
    parser.add_argument("--session")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add")
    add.add_argument("section", choices=[section for section in SECTIONS if section != "done"])
    add.add_argument("text")
    add.add_argument("--link", nargs=2, action="append", metavar=("LABEL", "URL"))
    for command in ("done", "drop"):
        commands.add_parser(command).add_argument("item_id")
    move = commands.add_parser("move")
    move.add_argument("item_id")
    move.add_argument("section")
    edit = commands.add_parser("edit")
    edit.add_argument("item_id")
    edit.add_argument("text")
    commands.add_parser("list")
    commands.add_parser("url")
    arguments = parser.parse_args()

    session_id = _session_id(arguments)
    if arguments.command == "add":
        _add(session_id, arguments)
    elif arguments.command == "done":
        _set_status(session_id, arguments.item_id, DONE, "done")
    elif arguments.command == "drop":
        _set_status(session_id, arguments.item_id, DISMISSED, find_item(read_brain(session_id), arguments.item_id)["section"])
    elif arguments.command == "move":
        _move(session_id, arguments.item_id, arguments.section)
    elif arguments.command == "edit":
        _edit(session_id, arguments.item_id, arguments.text)
    elif arguments.command == "list":
        _list(session_id)
    elif arguments.command == "url":
        print(f"{PAGE_URL}#{session_id}")


if __name__ == "__main__":
    main()
