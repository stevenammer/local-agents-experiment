#!/usr/bin/env bash
# Lean, metered one-shot Claude run. Usage: claude_task.sh MODEL MAX_TURNS "PROMPT"  (run inside the target worktree)
set -euo pipefail
export HEADROOM_BYPASS="${HEADROOM_BYPASS:-1}"   # experiments stay direct unless Headroom is the variable
here=$(cd "$(dirname "$0")" && pwd)
sid=$(cat /proc/sys/kernel/random/uuid)
claude -p "$3" --session-id "$sid" --model "$1" --max-turns "$2" \
  --settings "$here/run-settings.json" --strict-mcp-config --mcp-config '{"mcpServers":{}}' \
  --disable-slash-commands --permission-mode acceptEdits --allowedTools "Bash(node:*)" "Bash(npm test:*)" --tools "${TOOLS:-Read,Edit,Bash,Grep,Glob}" --output-format json </dev/null > "$here/../receipts/$sid.claude.json" || echo "claude exit $?" >&2
python3 "$here/meter.py" "$sid" | tee "$here/../receipts/$sid.meter.json"
