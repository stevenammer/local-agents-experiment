"""la-canary-v1: can a Kaggle 2xT4 serve Qwen3.6-35B-A3B and run mini-swe-agent on ONE screening task.
Writes canary-receipt.json always (success or not). Every serving choice is logged, none assumed."""
import glob, hashlib, json, os, shutil, subprocess, sys, tarfile, time
from pathlib import Path

W = Path('/kaggle/working'); WORK = Path('/tmp/work'); R = {'steps': {}, 'passed': False}
REPO, FILE = 'unsloth/Qwen3.6-35B-A3B-GGUF', 'Qwen3.6-35B-A3B-UD-Q4_K_M.gguf'
t0 = time.time()


F4_BLOCK = "## Reproduce first: named tests may not be here\n\nThe tests named in the task may not be in the working tree. Don't assume a named test file exists here, and don't treat the visible tests passing as proof that there's nothing to fix. The visible tests can all pass on unchanged code while the named behavior is still broken.\n\nBefore you edit any source file, first write a small reproduction of the named behavior: a short script or command that shows the behavior the task describes, using only what's in the working tree. Run it and read the output. If it doesn't show the problem, say what it showed and sharpen it or rethink your reading of the task before you edit. Only after you've run the reproduction do you fix the code, and then you run the same reproduction again to check the fix. Don't submit an empty patch just because the visible tests passed.\n"
def make_f4_config():
    import minisweagent
    src = Path(minisweagent.__file__).parent / 'config' / 'mini.yaml'
    txt = src.read_text()
    anchor = '## Command Execution Rules'
    assert txt.count(anchor) == 1, 'F4 anchor count %d' % txt.count(anchor)
    k = txt.index(anchor); ls = txt.rfind('\n', 0, k) + 1; ind = txt[ls:k]
    ins = '\n'.join((ind + l) if l else '' for l in F4_BLOCK.split('\n')) + '\n\n'
    new = txt[:ls] + ins + txt[ls:]
    Path('/tmp/mini_f4.yaml').write_text(new)
    R['f4_applied'] = True; R['f4_base_sha'] = hashlib.sha256(txt.encode()).hexdigest()[:12]; R['f4_new_sha'] = hashlib.sha256(new.encode()).hexdigest()[:12]

def sh(cmd, timeout=3600, **kw):
    s = time.time()
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout, **kw)
    return p.returncode, (p.stdout + p.stderr), round(time.time() - s, 1)

def step(name, fn):
    s = time.time()
    try:
        R['steps'][name] = {'ok': True, 'result': fn(), 'sec': round(time.time() - s, 1)}
    except Exception as e:
        R['steps'][name] = {'ok': False, 'error': repr(e)[-2500:], 'sec': round(time.time() - s, 1)}
        raise

def save():
    R['total_min'] = round((time.time() - t0) / 60, 1)
    (W / 'canary-receipt.json').write_text(json.dumps(R, indent=1))

T4K_MODEL = 'model: {}\n'  # v5 CONTROL: T4k off, everything else as v4

def main():
    step('gpu', lambda: sh('nvidia-smi --query-gpu=name,memory.total --format=csv; nvidia-smi | head -4')[1])
    BIN = ['/tmp/lc/build/bin/llama-server', '']
    def prebuilt():
        import json as _j, urllib.request
        rel = _j.load(urllib.request.urlopen('https://api.github.com/repos/ggml-org/llama.cpp/releases/latest'))
        tag = rel['tag_name']
        if not tag.startswith('b'):
            rel = _j.load(urllib.request.urlopen('https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=5'))[0]; tag = rel['tag_name']
        R['prebuilt_tag'] = tag
        a = [x['browser_download_url'] for x in rel['assets'] if 'ubuntu-cuda-12.8-x64' in x['name']]
        assert a, 'no cuda-12.8 assets'
        sh('mkdir -p /tmp/pb && cd /tmp/pb && for u in %s; do curl -sL -O "$u"; done && for f in *.tar.gz; do tar xzf "$f"; done' % ' '.join(a), timeout=1200)
        rc, o, _ = sh("find /tmp/pb -name llama-server | head -1")
        b = o.strip(); assert b, 'no llama-server in tarball'
        ld = ':'.join(sorted({os.path.dirname(x) for x in sh("find /tmp/pb -name '*.so*'")[1].split()}))
        cu = [x for x in sh("find / -name 'libcuda.so.1' -not -path '/proc/*' -not -path '*/stubs/*' 2>/dev/null | head -5")[1].split()]
        R['prebuilt_libcuda_dirs'] = cu
        if cu: ld = os.path.dirname(cu[0]) + ':' + ld
        rc, o, _ = sh('LD_LIBRARY_PATH=%s %s --version 2>&1 | tail -3; LD_LIBRARY_PATH=%s %s --list-devices 2>&1 | tail -5' % (ld, b, ld, b))
        R['prebuilt_probe'] = o[-600:]
        assert 'T4' in o or 'Tesla' in o or 'CUDA' in o, 'no CUDA device seen: ' + o[-300:]
        BIN[0] = b; BIN[1] = 'LD_LIBRARY_PATH=%s ' % ld
        return {'tag': tag, 'bin': b}
    def build():
        try:
            r = prebuilt(); R['build_mode'] = 'prebuilt'; return r
        except Exception as e:
            R['prebuilt_error'] = repr(e)[:500]; R['build_mode'] = 'compile'
        rc, o, s = sh('git clone --depth 1 https://github.com/ggml-org/llama.cpp /tmp/lc && git -C /tmp/lc rev-parse HEAD')
        R['llama_cpp_commit'] = o.strip().splitlines()[-1]
        rc, f, _ = sh("find / \\( -name 'libcuda.so' -o -name 'libcuda.so.1' \\) -not -path '/proc/*' 2>/dev/null | head -20")
        R['libcuda_found'] = f.strip().splitlines()
        cands = [x for x in R['libcuda_found'] if '/stubs/' in x] or [x for x in R['libcuda_found'] if x.endswith('libcuda.so')] or R['libcuda_found']
        drv = cands[0] if cands else ''
        R['libcuda_used'] = drv
        d = os.path.dirname(drv)
        rc, o, s = sh('cd /tmp/lc && cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=75 -DLLAMA_CURL=OFF '
                      '-DCMAKE_BUILD_TYPE=Release -DCUDA_CUDA_LIBRARY=%s -DCMAKE_LIBRARY_PATH=%s && LIBRARY_PATH=%s cmake --build build --target llama-server -j4' % (drv, d, d), timeout=3000)
        (W / 'build.log').write_text(o)
        assert rc == 0, o[-2500:]
        return s
    step('build_llama_cpp', build)
    def dl():
        sh('pip install -q huggingface_hub')
        from huggingface_hub import hf_hub_download
        p = hf_hub_download(REPO, FILE, local_dir='/tmp/m')
        return {'path': p, 'gb': round(os.path.getsize(p) / 1e9, 2)}
    step('download_model', dl)
    srv = subprocess.Popen(BIN[1] + BIN[0] + ' -m /tmp/m/%s -ngl 99 -c 65536 -fa on --jinja '
                           '--host 127.0.0.1 --port 8080 > /tmp/server.log 2>&1' % FILE, shell=True)
    def wait():
        import urllib.request
        for _ in range(120):
            try:
                urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3); return 'up'
            except Exception: time.sleep(5)
        raise RuntimeError('server never healthy: ' + open('/tmp/server.log').read()[-1500:])
    step('server_load', wait)
    R['vram_after_load'] = sh('nvidia-smi --query-gpu=memory.used --format=csv')[1]
    def speed():
        import urllib.request
        out = {}
        for name, prompt, n in (('prefill', 'word ' * 3000, 1), ('decode', 'Write a long story.', 200)):
            req = urllib.request.Request('http://127.0.0.1:8080/completion', json.dumps({'prompt': prompt, 'n_predict': n, 'cache_prompt': False}).encode(), {'Content-Type': 'application/json'})
            r = json.load(urllib.request.urlopen(req, timeout=600))
            out[name] = {k: r['timings'].get(k) for k in ('prompt_n', 'prompt_per_second', 'predicted_n', 'predicted_per_second')}
        return out
    step('speed', speed)
    R['tasks'] = {}
    def run_task(tid, base):
        W2 = Path('/tmp/work-' + tid); shutil.rmtree(W2, ignore_errors=True); shutil.copytree(base / 'parent', W2)
        spec = (base / 'spec.txt').read_text()
        sh('git init -q && git add -A && git -c user.email=a@b -c user.name=x commit -qm base', cwd=W2)
        base_sha = sh('git rev-parse HEAD', cwd=W2)[1].strip()
        env = dict(os.environ, OPENAI_API_BASE='http://127.0.0.1:8080/v1', OPENAI_API_KEY='x', MSWEA_CONFIGURED='true',
                   MSWEA_COST_TRACKING='ignore_errors', MSWEA_MODEL_NAME='openai/qwen')
        env.pop('GIT_DIR', None)
        task = spec + '\nMake the source change in the repo. Do not edit tests. Stop when done.'
        s0 = time.time(); err = None
        try:
            p = subprocess.run(['mini', '-c', '/tmp/mini_f4.yaml', '-c', '/tmp/t4k_model.yaml', '-m', 'openai/qwen', '-t', task, '-y', '--exit-immediately'], cwd=W2, env=env,
                               capture_output=True, text=True, timeout=1500)
            rc = p.returncode; tail = (p.stdout + p.stderr)[-1500:]
        except Exception as e:
            rc = -1; tail = repr(e)[-500:]
        for tj in glob.glob('/root/.config/mini-swe-agent/last_mini_run.traj.json'):
            shutil.copy(tj, W / ('traj-%s.json' % tid)); os.remove(tj)
        patch = subprocess.run('git add -N . && git diff ' + base_sha, shell=True, cwd=W2, capture_output=True, text=True).stdout
        (W / ('patch-%s.diff' % tid)).write_text(patch)
        return {'rc': rc, 'minutes': round((time.time() - s0) / 60, 1), 'patch_bytes': len(patch),
                'patch_sha256': hashlib.sha256(patch.encode()).hexdigest(), 'log_tail': tail}
    def batch():
        sh('pip install -q mini-swe-agent')
        Path('/tmp/t4k_model.yaml').write_text(T4K_MODEL)
        make_f4_config()  # X-F4: the ONE change vs v8
        os.makedirs('/tmp/pf', exist_ok=True)
        penv = dict(os.environ, OPENAI_API_BASE='http://127.0.0.1:8080/v1', OPENAI_API_KEY='x', MSWEA_CONFIGURED='true', MSWEA_COST_TRACKING='ignore_errors', MSWEA_MODEL_NAME='openai/qwen')
        pp = subprocess.run(['mini', '-c', '/tmp/mini_f4.yaml', '-c', '/tmp/t4k_model.yaml', '-m', 'openai/qwen', '-t', 'Run exactly this command and nothing else: echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT', '-y', '--exit-immediately'], cwd='/tmp/pf', env=penv, capture_output=True, text=True, timeout=300)
        R['preflight_tail'] = (pp.stdout + pp.stderr)[-800:]
        pj = '/root/.config/mini-swe-agent/last_mini_run.traj.json'
        R['t4k_applied'] = os.path.exists(pj) and ('< 4000' in json.dumps(json.load(open(pj)).get('info', {}).get('config', {})))
        if os.path.exists(pj): shutil.copy(pj, W / 'traj-preflight.json'); os.remove(pj)
        assert not R['t4k_applied'], 'v5 control: T4k must be OFF'
        R['mini_swe_agent_version'] = sh('pip show mini-swe-agent | grep -i ^version')[1].strip()
        R['input_listing'] = sh('find /kaggle/input -maxdepth 2 | head -30')[1]
        for sp in sorted(glob.glob('/kaggle/input/**/spec.txt', recursive=True)):
            base = Path(sp).parent; tid = base.name
            R['tasks'][tid] = run_task(tid, base); save()
        return {k: (v['rc'], v['patch_bytes'], v['minutes']) for k, v in R['tasks'].items()}
    step('batch', batch)
    R['passed'] = any(v['patch_bytes'] > 0 for v in R['tasks'].values())
    srv.terminate()

try:
    main()
except Exception as e:
    R['fatal'] = repr(e)[-1500:]
finally:
    for f in ('/tmp/server.log',):
        if os.path.exists(f): R['server_log_tail'] = open(f).read()[-2000:]
    save()
    print(json.dumps(R)[:6000])
