---
name: session-brain
description: Open the session brain page for this Claude session, the page of what to keep in mind (now, juggling, waiting on, to check, promises, consider). In Orca it opens as a browser tab in this terminal's workspace (an open one is reused); elsewhere in its own Chrome window. Use on /session-brain, or when Patrick says "open my brain page", "show the session brain" or "open the board".
---

# Session brain

Open the page for this session, then say in one line where it opened.

```bash
python3 ~/.claude/brain/open_page.py
```

- It starts the page's server first if it isn't answering.
- **In Orca** (`$ORCA_CLI_COMMAND` is set): a focused browser tab in the Orca workspace this terminal belongs to. An
  open page tab there is reused and switched to this session.
- **Elsewhere:** its own Chrome window (`--app`), or the default browser without Chrome.
- **Not installed** (`~/.claude/brain/open_page.py` is missing): tell Patrick to run
  `hooks/session-brain/install.sh` from the patrick-reynolds-skills repo. Don't install it yourself.
- Opening it changes nothing on the page. Keeping it current is the "Session brain page" rule in `~/.claude/CLAUDE.md`.
