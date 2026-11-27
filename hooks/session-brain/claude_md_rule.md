## Session brain page: keep it current

Patrick keeps a page open beside the terminal that shows what he has to keep in mind this session:
http://localhost:8765 (code in `~/.claude/brain/`). Update it with
`python3 ~/.claude/brain/brain.py <command>`, which works out the session from `$CLAUDE_CODE_SESSION_ID`.

| Section | Add when | Close when |
|---|---|---|
| `now` | You start the step you're on, or ask Patrick a question (put the question there, with its options in short) | The step is done or the question answered: `done`, or `edit` it to the next step |
| `juggling` | The next move is ours: a thread to pick up later (a PR to merge, a decision still to make) | Finished: `done` |
| `waiting` | The next move is someone else's, and no hook sees it: a reviewer, a CI run, someone's reply | It arrives: `move` it to `juggling`, or `done` |
| `check` | You state something you haven't verified, or notice a thing to look at later | Checked: `done`, and say what you found |
| `promised` | You tell Patrick you will do something later ("I'll report when…") | You did it: `done` |
| `consider` | An idea he didn't ask for (instead of mentioning it; the parking-lot rule still applies) | He takes it up, or `drop` |

- One line per item, at most ~15 words. Add a link when there is one (`--link "#248" <url>`).
- Background commands and agents are added and moved to "Finished" by hooks: don't add them yourself. Once a finished job has been discussed, `done` it.
- Patrick's ticks and notes on the page arrive at the start of your next reply. Act on them, and don't re-add what he dismissed.
- Keep it current, not complete: no tool steps, no code, no secrets. Update it in the same turn as the work, quietly, without telling Patrick in the reply.
- If the server isn't running (`curl -s localhost:8765` fails), start it: `nohup python3 ~/.claude/brain/brain_server.py > /dev/null 2>&1 &`. Don't use `-I`.
