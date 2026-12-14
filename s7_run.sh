#!/usr/bin/env bash
# s7_run.sh TASK_ID [MODEL]: arm A (Claude alone) on one task. Clean tree at the parent commit, Sonnet, vault gate.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd); root="$here/.."
id="$1"; model="${2:-sonnet}"
export HEADROOM_BYPASS=1
read -r repo parent files spec < <(python3 - "$id" <<'PY'
import json,sys
t=[x for x in json.load(open("tasks/public.json"))["tasks"] if x["id"]==sys.argv[1]][0]
print(t["repo"],t["parent"],",".join(t["source_files"]),"-")
PY
)
cd "$root"
case "$repo" in oss-sss) src=$HOME/oss-sss;; *) src=$HOME/worktrees/oss/$repo;; esac
tree=$(mktemp -d "/tmp/s7-$id-XXXX"); git -C "$src" worktree add --detach "$tree" "$parent" >/dev/null 2>&1 || { echo "FAIL worktree"; exit 1; }
prompt=$(python3 - "$id" <<'PY'
import json,sys
t=[x for x in json.load(open("tasks/public.json"))["tasks"] if x["id"]==sys.argv[1]][0]
print(t["spec"]+"\n\nEdit only these files: "+", ".join(t["source_files"])+". Do not edit tests. Make the smallest change that does what the spec says, then stop.")
PY
)
start=$(date +%s)
( cd "$tree" && "$here/claude_task.sh" "$model" 25 "$prompt" ) > "$root/receipts/s7-$id.log" 2>&1
mins=$(( ($(date +%s)-start)/60 ))
git -C "$tree" diff > "$root/receipts/s7-$id.patch"
LA_TASK="$id" python3 ~/.local/share/hidden-acceptance/vault.py run la-public-v1 --target "$tree" > "$root/receipts/s7-$id.vault.txt" 2>&1; rc=$?
sid=$(grep -o '"session": *"[^"]*"' "$root/receipts/s7-$id.log" | head -1 | cut -d'"' -f4)
echo "$id model=$model vault_rc=$rc minutes=$mins session=$sid patch_lines=$(wc -l < "$root/receipts/s7-$id.patch")" | tee -a "$root/receipts/s7.tsv"
git -C "$src" worktree remove --force "$tree"
