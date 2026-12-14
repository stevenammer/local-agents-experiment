#!/usr/bin/env python3
"""Log every real task: which lane tried it, outcome, rescue, cost. Exploratory data, NOT the sealed exam.
  route_log.py add --task T --repo R --lane {local,kaggle,codex,claude} --outcome {pass,fail,partial} \
      [--rescued-by LANE] [--minutes N] [--session-id UUID] [--gate "tests cmd"] [--note ...]
  route_log.py summary
Tokens: if --session-id is given, totals come from bin/meter.py. No private text is stored: keep --note short and non-secret."""
import argparse, csv, datetime, json, subprocess, sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
CSV = HERE.parent / 'routes.csv'
COLS = ['ts', 'task', 'repo', 'lane', 'outcome', 'rescued_by', 'minutes', 'session_id', 'tokens_json', 'gate', 'note']
LANES = {'local', 'kaggle', 'codex', 'claude'}

def meter(sid):
    try:
        p = subprocess.run([sys.executable, str(HERE / 'meter.py'), sid], capture_output=True, text=True, timeout=60)
        json.loads(p.stdout); return p.stdout.strip()
    except Exception:
        return ''

def add(a):
    if a.lane not in LANES: sys.exit('lane must be one of %s' % sorted(LANES))
    new = not CSV.exists()
    with CSV.open('a', newline='') as f:
        w = csv.writer(f)
        if new: w.writerow(COLS)
        w.writerow([datetime.datetime.now().isoformat(timespec='seconds'), a.task, a.repo, a.lane, a.outcome,
                    a.rescued_by or '', a.minutes or '', a.session_id or '', meter(a.session_id) if a.session_id else '',
                    a.gate or '', (a.note or '')[:200]])
    print('logged', a.task, a.lane, a.outcome)

def summary(_):
    if not CSV.exists(): sys.exit('no routes.csv yet')
    st = defaultdict(lambda: defaultdict(int))
    for r in csv.DictReader(CSV.open()):
        k = (r['lane'], r['repo']); st[k]['n'] += 1
        st[k][r['outcome']] += 1; st[k]['rescued'] += bool(r['rescued_by'])
    print('lane / repo: n, pass, fail, partial, rescued')
    for (lane, repo), s in sorted(st.items()):
        print(f"{lane:7} {repo:16} n={s['n']} pass={s['pass']} fail={s['fail']} partial={s['partial']} rescued={s['rescued']}")

p = argparse.ArgumentParser(); sub = p.add_subparsers(dest='c', required=True)
q = sub.add_parser('add')
for n in ('task', 'repo', 'lane', 'outcome'): q.add_argument('--' + n, required=True)
for n in ('rescued-by', 'minutes', 'session-id', 'gate', 'note'): q.add_argument('--' + n)
q.set_defaults(f=add); sub.add_parser('summary').set_defaults(f=summary)
a = p.parse_args(); a.f(a)
