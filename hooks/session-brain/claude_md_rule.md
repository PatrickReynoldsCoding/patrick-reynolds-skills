## Session brain page: keep it current

Patrick keeps a page open beside the terminal that shows what he has to keep in mind this session:
http://localhost:8765 (code in `~/.claude/brain/`). Update it with
`python3 ~/.claude/brain/brain.py <command>`, which works out the session from `$CLAUDE_CODE_SESSION_ID`.

| Section | Add when | Close when |
|---|---|---|
| `now` | You start the step you're on, or ask Patrick a question (put the question there, with its options as details) | The step is done or the question answered: `done`, or `edit` it to the next step |
| `juggling` | A decision is in the air that we'll deal with soon: the queue of what's next, in the order Patrick will take them. Something nobody has confirmed yet goes in its `Check` group (`add check "…"`) | Decided or checked: `done` (say what you found) |
| `waiting` | The next move is someone else's and no hook sees it: a reviewer, a CI run, someone's reply. All PR reviews are one `PR reviews` group, one entry per PR (`--group "PR reviews"`) | It arrives: `move` it to `juggling` or `results`, or `done` |
| `results` | Something came back for Patrick to look at (hooks add finished background agents and commands; add a 1–3 line summary with `detail`) | He has looked: `done` |
| `promised` | You tell Patrick you will do something later ("I'll report when…") | You did it: `done` |
| `consider` | An idea he didn't ask for (instead of mentioning it; the parking-lot rule still applies) | He takes it up, or `drop` |

- One line per item, at most ~15 words. Put more in `--detail` lines (shown when Patrick opens the item), and add a
  link when there is one (`--link "#248" <url>`).
- Keep Juggling short and in Patrick's order: new items go last; use `order <id> <n>` only when he asks. When he
  drags the queue into a new order, follow it.
- Background commands and agents are added by hooks and moved to Results when they finish: don't add them yourself.
- Patrick's ticks, notes and reorders on the page arrive at the start of your next reply. Act on them, and don't
  re-add what he dismissed.
- Keep it current, not complete: no tool steps, no code, no secrets. Update it in the same turn as the work, quietly,
  without telling Patrick in the reply.
- If the server isn't running (`curl -s localhost:8765` fails), start it:
  `launchctl kickstart -k gui/$(id -u)/com.paddymac.session-brain`.
