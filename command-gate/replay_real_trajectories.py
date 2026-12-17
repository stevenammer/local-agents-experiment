"""Replay real Kaggle trajectories through command_gate: python3 -I replay_real_trajectories.py BUNDLE_DIR TRAJ_DIR (SHOW=1 lists blocks)."""
import json, sys, os, re, collections, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'context-pack'))
import command_gate, context_pack
bundle, trajdir = sys.argv[1], sys.argv[2]
tot = collections.Counter()
for tp in sorted(glob.glob(os.path.join(trajdir, 'traj-*.json'))):
    task = os.path.basename(tp)[5:-5]
    if task == 'preflight':
        edits, tests, root = [], [], '.'
    else:
        spec = open(os.path.join(bundle, task, 'spec.txt')).read()
        edits, _ = context_pack.parse_spec(spec)
        repo = os.path.join(bundle, task, 'parent')
        tests = []
        for dp, dn, fn in os.walk(repo):
            dn[:] = [d for d in dn if d not in ('.git', 'node_modules')]
            for f in fn:
                rel = os.path.relpath(os.path.join(dp, f), repo)
                if re.search(r'(^|/)(tests?|__tests__)/|\.test\.|\.spec\.|(^|/)test_', rel):
                    tests.append(rel)
    msgs = json.load(open(tp)).get('messages', [])
    cmds = []
    for m in msgs:
        for tc in (m.get('tool_calls') or []):
            try:
                a = json.loads(tc['function']['arguments'])
            except Exception:
                continue
            if isinstance(a, dict) and 'command' in a:
                cmds.append(a['command'])
    c = collections.Counter()
    for cmd in cmds:
        r = command_gate.classify(cmd, edits, tests, repo_root=('/tmp/work-'+task if task!='preflight' else '.'))
        k = r[0] if isinstance(r, tuple) else getattr(r, 'kind', str(r))
        c[str(k)] += 1
        if str(k) in ("EDIT_FORBIDDEN","UNKNOWN") and os.environ.get("SHOW"): print("   ", str(k)[:6], repr(cmd[:70]), "|", str(r[1] if isinstance(r, tuple) else getattr(r,"reason",""))[:90])
    tot.update(c)
    print(task[-4:] if task != 'preflight' else 'preflight', len(cmds), dict(c))
print('TOTAL', sum(tot.values()), dict(tot))
