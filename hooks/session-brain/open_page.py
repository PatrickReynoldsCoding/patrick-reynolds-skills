#!/usr/bin/env python3
"""Opens the session brain page for the current Claude session.

In Orca: a browser tab in this terminal's Orca workspace, focused; an open page tab is reused rather than opened twice.
Elsewhere: Session Brain.app (its own Chrome window). Starts the server first if it isn't answering.

  open_page.py            the current session ($CLAUDE_CODE_SESSION_ID)
"""

import json
import os
import subprocess
import sys
import time
import urllib.request
from typing import List, Optional

PAGE_URL = "http://localhost:8765/"
LAUNCH_AGENT = "com.paddymac.session-brain"
APP = os.path.expanduser("~/Applications/Session Brain.app")
ORCA_TIMEOUT_SECONDS = 20


def server_answers() -> bool:
    try:
        urllib.request.urlopen(PAGE_URL, timeout=1)
        return True
    except OSError:
        return False


def start_server_if_down() -> None:
    if server_answers():
        return
    subprocess.run(["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/{LAUNCH_AGENT}"], check=False)
    for _ in range(20):
        if server_answers():
            return
        time.sleep(0.5)
    sys.exit("The session brain server didn't start: see ~/.claude/brain/server.log")


def orca_json(orca: str, arguments: List[str]) -> dict:
    output = subprocess.run([orca, *arguments, "--json"], capture_output=True, text=True, timeout=ORCA_TIMEOUT_SECONDS)
    return json.loads(output.stdout)


def orca_workspace_of_this_terminal(orca: str) -> Optional[str]:
    """Several Orca workspaces can share a folder, so the workspace is found by the agent session running in it."""
    agent_session_id = os.environ.get("ORCA_AGENT_SESSION_ID")
    if agent_session_id is None:
        return None
    listing = orca_json(orca, ["worktree", "ps"])
    workspaces = listing.get("result", listing)
    if isinstance(workspaces, dict):
        workspaces = workspaces.get("worktrees", [])
    for workspace in workspaces:
        for agent in workspace.get("agents") or []:
            if agent.get("orcaSessionId") == agent_session_id:
                return workspace["worktreeId"]
    return None


def existing_page_tab(orca: str, workspace: str) -> Optional[str]:
    listing = orca_json(orca, ["tab", "list", "--worktree", workspace])
    tabs = listing.get("result", listing)
    if isinstance(tabs, dict):
        tabs = tabs.get("tabs", [])
    for tab in tabs:
        if str(tab.get("url", "")).startswith(PAGE_URL):
            return tab.get("browserPageId")
    return None


def open_in_orca(orca: str, page: str) -> bool:
    workspace = orca_workspace_of_this_terminal(orca)
    if workspace is None:
        return False
    page_tab = existing_page_tab(orca, workspace)
    if page_tab is not None:
        subprocess.run([orca, "goto", "--url", page, "--page", page_tab, "--worktree", workspace], check=True, capture_output=True, timeout=ORCA_TIMEOUT_SECONDS)
        subprocess.run([orca, "tab", "switch", "--page", page_tab, "--worktree", workspace, "--focus"], check=True, capture_output=True, timeout=ORCA_TIMEOUT_SECONDS)
    else:
        subprocess.run([orca, "tab", "create", "--url", page, "--worktree", workspace, "--focus"], check=True, capture_output=True, timeout=ORCA_TIMEOUT_SECONDS)
    print(f"Opened in Orca: {page}")
    return True


def main() -> None:
    start_server_if_down()
    session_id = os.environ.get("CLAUDE_CODE_SESSION_ID")
    page = PAGE_URL + (f"#{session_id}" if session_id is not None else "")
    orca = os.environ.get("ORCA_CLI_COMMAND")
    if orca is not None and open_in_orca(orca, page):
        return
    if os.path.isdir("/Applications/Google Chrome.app"):
        subprocess.run(["open", "-na", "Google Chrome", "--args", f"--app={page}"], check=True)
    else:
        subprocess.run(["open", page], check=True)
    print(f"Opened: {page}")


if __name__ == "__main__":
    main()
