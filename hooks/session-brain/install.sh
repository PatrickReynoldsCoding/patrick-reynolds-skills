#!/bin/bash
# Installs the session brain page on this Mac. Safe to run again: every step replaces or skips what is already there.
#   1. copies the code to ~/.claude/brain
#   2. a LaunchAgent starts the page's server at login and restarts it if it stops
#   3. "Session Brain.app" in ~/Applications opens the page (drag it to the Dock)
#   4. wires the hooks into ~/.claude/settings.json (a backup is kept)
#   5. adds the "keep it current" rule to ~/.claude/CLAUDE.md, unless it is there already
set -euo pipefail

SOURCE="$(cd "$(dirname "$0")" && pwd)"
BRAIN="$HOME/.claude/brain"
PYTHON="$(command -v python3)"
LABEL="com.paddymac.session-brain"
AGENT_PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
APP="$HOME/Applications/Session Brain.app"
PAGE="http://localhost:8765/"

echo "1. Code → $BRAIN"
mkdir -p "$BRAIN"
cp "$SOURCE"/brain_store.py "$SOURCE"/brain.py "$SOURCE"/brain_server.py "$SOURCE"/brain_hooks.py "$SOURCE"/open_page.py "$SOURCE"/page.html "$SOURCE"/mock.html "$SOURCE"/brain_cost.py "$SOURCE"/claude_md_rule.md "$SOURCE"/migrate_to_groups.py "$BRAIN"/
# Pages made before groups and Results: To check becomes a Check group, finished jobs move to Results. Safe to rerun.
(cd "$BRAIN" && "$PYTHON" migrate_to_groups.py > /dev/null)

echo "2. Server at login: $AGENT_PLIST"
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$AGENT_PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PYTHON</string>
    <string>$BRAIN/brain_server.py</string>
  </array>
  <key>WorkingDirectory</key><string>$BRAIN</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardErrorPath</key><string>$BRAIN/server.log</string>
</dict>
</plist>
EOF
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$AGENT_PLIST"

echo "3. App: $APP"
mkdir -p "$HOME/Applications"
rm -rf "$APP"
osacompile -o "$APP" \
  -e "do shell script \"curl -s -o /dev/null --max-time 1 $PAGE || (launchctl kickstart -k gui/\$(id -u)/$LABEL; sleep 2)\"" \
  -e 'if (do shell script "test -d \"/Applications/Google Chrome.app\" && echo yes || echo no") is "yes" then' \
  -e "do shell script \"open -na \\\"Google Chrome\\\" --args --app=$PAGE\"" \
  -e 'else' \
  -e "open location \"$PAGE\"" \
  -e 'end if'
cp "$SOURCE/app/SessionBrain.icns" "$APP/Contents/Resources/applet.icns"
rm -f "$APP/Contents/Resources/Assets.car"
/usr/libexec/PlistBuddy -c "Delete :CFBundleIconName" "$APP/Contents/Info.plist" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Add :CFBundleIdentifier string $LABEL-app" "$APP/Contents/Info.plist" 2>/dev/null \
  || /usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier $LABEL-app" "$APP/Contents/Info.plist"
codesign --force --deep -s - "$APP"
touch "$APP"

echo "4. Hooks → ~/.claude/settings.json"
mkdir -p "$HOME/.claude/backups"
[ -f "$HOME/.claude/settings.json" ] && cp "$HOME/.claude/settings.json" "$HOME/.claude/backups/settings.json.before-session-brain-$(date +%Y%m%d%H%M%S)"
"$PYTHON" - <<'EOF'
import json, os
path = os.path.expanduser("~/.claude/settings.json")
settings = json.load(open(path)) if os.path.exists(path) else {}
hooks = settings.setdefault("hooks", {})
command = "python3 $HOME/.claude/brain/brain_hooks.py "
wanted = {("UserPromptSubmit", None): "prompt", ("Stop", None): "check-done",
          ("SubagentStop", None): "check-done", ("PostToolUse", "Bash|Agent"): "started"}
for (event, matcher), subcommand in wanted.items():
    entries = [entry for entry in hooks.get(event, [])
               if not any("brain_hooks.py" in hook.get("command", "") for hook in entry.get("hooks", []))]
    entry = {"hooks": [{"type": "command", "command": command + subcommand, "timeout": 5}]}
    if matcher is not None:
        entry["matcher"] = matcher
    hooks[event] = entries + [entry]
json.dump(settings, open(path, "w"), indent=2)
EOF

echo "5. Rule → ~/.claude/CLAUDE.md (an older copy is replaced)"
touch "$HOME/.claude/CLAUDE.md"
if ! grep -q "^## Session brain page: keep it current" "$HOME/.claude/CLAUDE.md"; then
  # The cost estimate counts the rule only in sessions that started after it was added.
  date -u +%Y-%m-%dT%H:%M:%S+00:00 > "$BRAIN/rule_added_at"
fi
cp "$HOME/.claude/CLAUDE.md" "$HOME/.claude/backups/CLAUDE.md.before-session-brain-$(date +%Y%m%d%H%M%S)"
"$PYTHON" - "$SOURCE/claude_md_rule.md" <<'EOF'
import os, re, sys
heading = "## Session brain page: keep it current"
path = os.path.expanduser("~/.claude/CLAUDE.md")
rule = open(sys.argv[1]).read().rstrip("\n") + "\n"
text = open(path).read()
if heading not in text:
    text = text.rstrip("\n") + "\n\n" + rule
else:
    start = text.index(heading)
    following = re.search(r"^## ", text[start + len(heading):], re.MULTILINE)
    end = start + len(heading) + following.start() if following else len(text)
    text = text[:start] + rule + ("\n" + text[end:] if following else "")
open(path, "w").write(text)
EOF

echo "Done. Page: $PAGE  App: $APP (drag it to the Dock)"
