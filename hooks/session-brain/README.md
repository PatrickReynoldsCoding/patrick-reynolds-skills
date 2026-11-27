# session-brain (a page of what to keep in mind this session)

## What this does

A page on http://localhost:8765, kept open beside the terminal, that shows what you are juggling in a Claude Code
session. Claude adds to it as you work, hooks add background jobs on their own, and you can tick items off.

| Section | What's in it | Added by |
|---|---|---|
| Now | The one thing in hand: the step Claude is on, or the question it is waiting for you to answer | Claude |
| Juggling | A queue of the decisions in the air, numbered in the order you'll take them (drag to reorder). Things nobody has confirmed yet sit in its Check group | Claude |
| Waiting on | Out of our hands: one PR reviews group (an entry per PR), CI and eval runs, background agents, with how long they've waited | hooks, Claude |
| Results | What came back from a background agent or command, for you to look at | hooks, Claude |
| I promised | Things Claude said it would do later | Claude |
| Consider | Ideas you didn't ask for (folded) | Claude |
| Done today | What finished today (folded, faded) | Claude, you |

- **Click an entry** to open it: a group shows its entries, others show their detail lines.
- **Empty panels are hidden.**

- **One page per session.** A slim dropdown at the top switches between the sessions whose Claude process is running,
  labelled Orca or terminal. Tick "older sessions" to see closed ones.
- **What you can do on it:** tick an item off ✓, dismiss it ×, add a note ✎, drag the Juggling queue into your order, or
  type a note to Claude at the top.
  Claude sees your changes, including the new queue order, at the start of its next reply. Answers to Claude's questions still go in the terminal.
- **A guide:** the ? button at the top explains each section, the buttons and how your changes reach Claude
  (`http://localhost:8765/?guide` opens it straight away). Hovering a section's title says what it holds.
- **Quiet attention:** a changed item glows for a minute, and the tab title shows a count of changes you haven't seen.
- **What it costs:** the top right shows "Brain ~$0.41 · session $54.08": an estimate of what the page has cost
  the session (about ±20%), and the session's exact total, both at API prices. Hover it for the breakdown.
- **Not on it:** code, logs, every tool step, secrets. One line per item, at most 5 shown per section.

## Mock

`http://localhost:8765/mock` is a design mock with made-up data, for trying ideas before they reach the real page: a
reorderable Juggling queue (decisions in the order you'll take them), groups ("Check", "PR reviews") whose entries
open into detail lines, a Results panel for what came back from agents and runs, and panels that hide while empty.
Changes stay in that browser tab ("Reset mock" undoes them).

## Install

```
./install.sh
```

Then drag `~/Applications/Session Brain.app` to the Dock: it starts the server if it isn't running and opens the page in
its own Chrome window (or your browser without Chrome). Or type `/session-brain` in a session (the skill of the same
name): in Orca it opens as a browser tab split to the right of that terminal. `install.sh` can be run again after a change: it
replaces every part.

| Part | Where |
|---|---|
| Code | `~/.claude/brain/` |
| Server, started at login and restarted if it stops | `~/Library/LaunchAgents/com.paddymac.session-brain.plist` (log: `~/.claude/brain/server.log`) |
| App | `~/Applications/Session Brain.app` (icon: `app/SessionBrain.icns`, drawn from `app/icon.html`) |
| Hooks | `~/.claude/settings.json` (a backup goes to `~/.claude/backups/`) |
| Rule telling Claude when to add to each section | appended to `~/.claude/CLAUDE.md` from `claude_md_rule.md` |
| Each session's items | `~/.claude/notes/sessions/<session id>.brain.json` |

## How it works

- **`brain.py`**, Claude's command line: `add <section> "<text>" [--detail "<line>"] [--link <label> <url>] [--group "<name>"]`
  (`add check "…"` is the Check group in Juggling), `detail <id> "<line>"`, `order <id> <n>`, `done <id>`, `drop <id>`
  (a group: with its open entries), `move <id> <section>`, `edit <id> "<text>"`, `list`, `url`. The session comes from
  `$CLAUDE_CODE_SESSION_ID`.
- **`open_page.py`** opens the page for the current session: in Orca a tab in the terminal's workspace (found from
  `$ORCA_AGENT_SESSION_ID` in `orca worktree ps`), split to the right; Orca only splits a tab it creates, so an open page
  tab is closed and opened again. Elsewhere a Chrome `--app` window.
- **`brain_server.py`** serves the page and its data. Running sessions come from Claude Code's `~/.claude/sessions/*.json`
  (one per running process); names come from the session's title in its transcript.
- **`brain_cost.py`** reads the session's transcript (only new lines on each call). The session total is exact from
  each request's token counts. The brain's share is counted from text (characters / 4) at the request's model's
  prices: each `brain.py` / `open_page.py` command and its result (written to the cache once, then read on every
  later request), the prompt hook's notes, and the CLAUDE.md rule for sessions that started after `rule_added_at`.
- **`brain_hooks.py`**:

  | Hook | What it does |
  |---|---|
  | `PostToolUse` (Bash, Agent) | A background command or agent goes into Waiting on. A subagent's own jobs and foreground commands don't. |
  | `Stop`, `SubagentStop` | A waiting job that's no longer in the payload's running `background_tasks` moves to Results. |
  | `UserPromptSubmit` | Your ticks, dismissals, notes and queue order since Claude's last reply go into its context, once each. |

  A failing hook writes to `~/.claude/brain/hook_errors.log` and never interrupts the session.

## What it costs in tokens

- The page, the server and the job hooks: none.
- Your page changes: a few lines in Claude's context, only on the prompt after you change something.
- Claude's own updates: one short `brain.py` command per item. The page's top right shows the running estimate.

## Uninstall

```
launchctl bootout gui/$(id -u)/com.paddymac.session-brain
rm ~/Library/LaunchAgents/com.paddymac.session-brain.plist
rm -rf ~/.claude/brain "$HOME/Applications/Session Brain.app"
```

Then remove the `brain_hooks.py` hooks from `~/.claude/settings.json`, and the "Session brain page" section from
`~/.claude/CLAUDE.md`.
