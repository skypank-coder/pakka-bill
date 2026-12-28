"""Asks the official Patram 1.5 weights every question in jobs.jsonl and saves each answer with its token probabilities.

  python gpu/run.py --mode vllm4      one 16 GB T4 (free Colab): 4-bit weights in vLLM
  python gpu/run.py --mode vllm16x2   two T4s (free Kaggle): the full 16-bit weights split over both
  python gpu/run.py --mode vllm16     one GPU with 20 GB or more

Needs HF_TOKEN with access to bharatgenai/Patram1.5-7B. Answers are added to --out one by one, so a stopped run can go on.
"""
import argparse, base64, collections, concurrent.futures as cf, glob, io, json, os, pathlib, signal, subprocess, sys, threading, time, urllib.request, zipfile
from PIL import Image

MODEL = 'bharatgenai/Patram1.5-7B'
FLAGS = {'vllm4': ['--quantization', 'bitsandbytes', '--dtype', 'float16', '--gpu-memory-utilization', '0.90'],
         'vllm16x2': ['--tensor-parallel-size', '2', '--dtype', 'float16', '--gpu-memory-utilization', '0.90'],
         'vllm16': ['--dtype', 'bfloat16', '--gpu-memory-utilization', '0.90']}
T0 = time.time()


def log(*a): print(f'[{time.time() - T0:7.1f}s]', *a, flush=True)
def sh(c): return subprocess.run(c, shell=True, capture_output=True, text=True)


def install(venv='/tmp/v'):
    """vLLM in its own environment, with the patch that ships next to the weights."""
    from huggingface_hub import snapshot_download
    with cf.ThreadPoolExecutor(2) as ex:
        w = ex.submit(snapshot_download, MODEL, local_dir='/tmp/patram', max_workers=8, token=os.environ['HF_TOKEN'])
        i = ex.submit(sh, f'pip install -q uv; test -x {venv}/bin/vllm || (uv venv -q -p 3.12 {venv} && uv pip install -q -p {venv}/bin/python vllm==0.30.0 bitsandbytes pillow)')
        path = w.result(); log('official weights ready'); r = i.result(); log('vLLM installed' if r.returncode == 0 else r.stderr[-1500:])
    site = sh(f'{venv}/bin/python -c "import vllm,os;print(os.path.dirname(vllm.__file__))"').stdout.strip().split('\n')[-1]
    r = sh(f'cp {path}/vllm_patch/patram15_vllm0.30.0_patched.py {site}/model_executor/models/patram15.py && VLLM_SITE={site} {venv}/bin/python {path}/vllm_patch/register_arch.py'); log('patch', r.stdout[-200:], r.stderr[-300:])
    return path, f'{venv}/bin/vllm'


def serve(path, vllm, mode, seqs, length, extra):
    cmd = [vllm, 'serve', path, '--served-model-name', 'patram', '--port', '8000', '--max-model-len', str(length), '--max-num-seqs', str(seqs), '--limit-mm-per-prompt', '{"image": 1, "video": 0}',
           '--chat-template', f'{path}/vllm_patch/chat_template_trained.jinja', '--trust-remote-code', *FLAGS[mode], *extra]
    p = subprocess.Popen(cmd, stdout=open('/tmp/serve.log', 'w'), stderr=subprocess.STDOUT, preexec_fn=os.setsid); t = time.time()
    while time.time() - t < 1200 and p.poll() is None:
        if 'patram' in sh('curl -s -m 3 localhost:8000/v1/models').stdout: log('model is up'); return p
        time.sleep(4)
    log('the model did not start\n' + open('/tmp/serve.log').read()[-6000:]); sys.exit(1)


def ask(root, j):
    im = Image.open(root / j['img']).convert('RGB'); w, h = im.size; a, b, c, d = j['box']
    if (a, b, c, d) != (0, 0, 1, 1): im = im.crop((int(a * w), int(b * h), int(c * w), int(d * h)))
    f = io.BytesIO(); im.save(f, 'PNG'); t = time.time()
    body = dict(model='patram', temperature=0, max_tokens=j['max'], logprobs=True, messages=[dict(role='user', content=[dict(type='image_url', image_url=dict(url='data:image/png;base64,' + base64.b64encode(f.getvalue()).decode())), dict(type='text', text=j['prompt'])])])
    r = json.load(urllib.request.urlopen(urllib.request.Request('http://localhost:8000/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=900)); c = r['choices'][0]
    return dict(id=j['id'], name=j['name'], text=c['message']['content'], lp=[[x['token'], round(x['logprob'], 4)] for x in c['logprobs']['content']], sec=round(time.time() - t, 2), tokens_in=r['usage']['prompt_tokens'], cut=c['finish_reason'] == 'length')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--mode', default='vllm4', choices=FLAGS); p.add_argument('--jobs', default='jobs.jsonl'); p.add_argument('--pages', default='pages'); p.add_argument('--out', default='answers.jsonl')
    p.add_argument('--limit', type=int, default=0, help='pages per test set, 0 for all'); p.add_argument('--seqs', type=int, default=8); p.add_argument('--length', type=int, default=8192); p.add_argument('--keep', action='store_true', help='leave the model running'); p.add_argument('--extra', default='')
    o = p.parse_args(); root = pathlib.Path(o.pages); out = pathlib.Path(o.out)
    jobs = [json.loads(l) for l in open(o.jobs, encoding='utf-8')]; have = {(r['id'], r['name']) for r in map(json.loads, open(out, encoding='utf-8'))} if out.exists() else set()
    pages = collections.OrderedDict(); [pages.setdefault(j['id'], []).append(j) for j in jobs]
    if o.limit:
        by = collections.defaultdict(list); [by[v[0]['set'] + v[0]['split']].append(k) for k, v in pages.items()]
        keep = {k for v in by.values() for k in v[::max(1, len(v) // o.limit)][:o.limit]}; pages = {k: v for k, v in pages.items() if k in keep}
    pages = {k: [j for j in v if (j['id'], j['name']) not in have] for k, v in pages.items()}; pages = {k: v for k, v in pages.items() if v}; total = sum(map(len, pages.values()))
    log(f'{total} questions on {len(pages)} pages to go, {len(have)} already answered')
    up = 'patram' in sh('curl -s -m 3 localhost:8000/v1/models').stdout; server = None if up else serve(*install(), o.mode, o.seqs, o.length, o.extra.split())
    f, lock, n, t = open(out, 'a', encoding='utf-8'), threading.Lock(), [0], time.time()

    def page(js):
        js = sorted(js, key=lambda j: tuple(j['box']) != (0, 0, 1, 1))  # questions about the same picture go together, so vLLM reads that picture once
        for j in js:
            for k in range(3):
                try: r = ask(root, j); break
                except Exception as e: err = e; time.sleep(3)
            else: log('failed', j['id'], j['name'], repr(err)[:200]); continue
            with lock:
                f.write(json.dumps(r, ensure_ascii=False) + '\n'); f.flush(); n[0] += 1
                if n[0] <= 8 or n[0] % 100 == 0: s = time.time() - t; log(f'{n[0]}/{total}, {(total - n[0]) * s / n[0] / 60:.0f} min left;', j['id'], j['name'], r['tokens_in'], 'in;', r['text'][:220].replace('\n', ' '))
    with cf.ThreadPoolExecutor(o.seqs) as ex: list(ex.map(page, pages.values()))
    s = time.time() - t; log(f'{n[0]} answers in {s:.0f}s, {n[0] * 3600 / max(s, 1):.0f} an hour')
    out.with_name('speed.json').write_text(json.dumps(dict(mode=o.mode, answers=n[0], seconds=round(s, 1), gpu=sh('nvidia-smi --query-gpu=name,memory.total --format=csv,noheader').stdout.strip())))
    if server and not o.keep: os.killpg(server.pid, signal.SIGTERM)


if __name__ == '__main__': main()
