#!/usr/bin/env python3
"""Sum Claude token usage for session ids, subagents included. Usage: meter.py ID [ID...]"""
import glob, json, os, sys

KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


def meter(session_id, root=os.path.expanduser("~/.claude/projects")):
    files = glob.glob(f"{root}/*/{session_id}.jsonl") + glob.glob(f"{root}/*/{session_id}/subagents/**/*.jsonl", recursive=True)
    per = {}
    for path in files:
        for line in open(path, errors="ignore"):
            try:
                m = json.loads(line)["message"]
                u, mid = m["usage"], m["id"]
            except (ValueError, KeyError, TypeError):
                continue
            row = per.setdefault(mid, dict.fromkeys(KEYS, 0))
            for k in KEYS:  # streamed duplicates: keep the largest value seen
                row[k] = max(row[k], u.get(k) or 0)
    out = {k: sum(r[k] for r in per.values()) for k in KEYS}
    out.update(calls=len(per), files=len(files), total=sum(out[k] for k in KEYS))
    return out


if __name__ == "__main__":
    for sid in sys.argv[1:]:
        print(json.dumps({"session": sid, **meter(sid)}))
