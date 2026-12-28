"""Runs Patram 1.5 over every question in jobs.jsonl on Kaggle's two T4 GPUs and saves each answer with its token probabilities.
Uses the official gated weights with the owner's own read-only key. MODE: vllm (both GPUs, 16-bit) or nf4 (one 4-bit copy per GPU)."""
import subprocess, sys, time, os, json, base64, io, glob, zipfile, pathlib, threading, urllib.request, concurrent.futures as cf
MODE, LIMIT = 'vllm', 0
T0 = time.time(); log = lambda *a: print(f'[{time.time()-T0:7.1f}s]', *a, flush=True)
sh = lambda c, **k: subprocess.run(c, shell=True, capture_output=True, text=True, **k)
find = lambda n: glob.glob(f'/kaggle/input/**/{n}', recursive=True)[0]
KEY = open(find('key.txt')).read().strip(); os.environ['HF_TOKEN'] = KEY
log(sh('nvidia-smi -L; python --version; df -h /tmp /kaggle/working | cat').stdout)
jobs = [json.loads(l) for l in open(find('jobs.jsonl'))]; pages = glob.glob('/kaggle/input/**/bills', recursive=True)
if pages: ROOT = pathlib.Path(pages[0]).parent
else: zipfile.ZipFile(find('pages.zip')).extractall('/tmp/pages'); ROOT = pathlib.Path('/tmp/pages')
if LIMIT:
    ids = {}; [ids.setdefault(j['set'] + j['split'], []).append(j['id']) for j in jobs if j['id'] not in ids.get(j['set'] + j['split'], [])]
    keep = {i for v in ids.values() for i in v[:: max(1, len(v) // LIMIT)][:LIMIT]}; jobs = [j for j in jobs if j['id'] in keep]
log(len(jobs), 'questions on', len({j['id'] for j in jobs}), 'pages')
from huggingface_hub import snapshot_download
P = snapshot_download('bharatgenai/Patram1.5-7B', local_dir='/tmp/patram', max_workers=8, token=KEY); log('official weights downloaded')
from PIL import Image
OUT = open('/kaggle/working/answers.jsonl', 'w'); lock = threading.Lock(); done = [0]
def cut(j):
    im = Image.open(ROOT / j['img']).convert('RGB'); w, h = im.size; b = j['box']; return im if tuple(b) == (0, 0, 1, 1) else im.crop((int(b[0] * w), int(b[1] * h), int(b[2] * w), int(b[3] * h)))
def save(j, text, lp, sec, n_in):
    with lock:
        OUT.write(json.dumps(dict(id=j['id'], name=j['name'], text=text, lp=lp, sec=round(sec, 2), tokens_in=n_in)) + '\n'); OUT.flush(); done[0] += 1
        if done[0] in (1, 2, 3, 4, 5, 6, 12, 25, 50) or done[0] % 200 == 0: log(done[0], 'answered;', j['id'], j['name'], text[:300].replace('\n', ' '))
def chart(): log('peak memory', sh('nvidia-smi --query-gpu=memory.used --format=csv').stdout.replace('\n', ' '))
if MODE == 'vllm':
    r = sh('pip install -q uv && uv venv -q -p 3.12 /tmp/v && uv pip install -q -p /tmp/v/bin/python vllm==0.30.0 pillow'); log('install', r.returncode, r.stderr[-600:])
    S = sh('/tmp/v/bin/python -c "import vllm,os;print(os.path.dirname(vllm.__file__))"').stdout.strip().split('\n')[-1]
    log(S, sh(f'cp {P}/vllm_patch/patram15_vllm0.30.0_patched.py {S}/model_executor/models/patram15.py; VLLM_SITE={S} /tmp/v/bin/python {P}/vllm_patch/register_arch.py').stdout)
    def serve(extra):
        f = open('/tmp/serve.log', 'w'); p = subprocess.Popen(f'/tmp/v/bin/vllm serve {P} --served-model-name patram --port 8000 --max-model-len 10240 --limit-mm-per-prompt \'{{"image": 1, "video": 0}}\' --chat-template {P}/vllm_patch/chat_template_trained.jinja --trust-remote-code --dtype float16 {extra}', shell=True, stdout=f, stderr=subprocess.STDOUT, preexec_fn=os.setsid); t = time.time()
        while time.time() - t < 900 and p.poll() is None:
            if 'patram' in sh('curl -s -m 3 localhost:8000/v1/models').stdout: log('serving', extra); return p
            time.sleep(5)
        log('SERVE FAILED', extra, '\n', open('/tmp/serve.log').read()[-5000:]); sh('pkill -9 -f vllm'); time.sleep(8)
    p = serve('--tensor-parallel-size 2 --gpu-memory-utilization 0.90 --max-num-seqs 16') or serve('--pipeline-parallel-size 2 --gpu-memory-utilization 0.90 --max-num-seqs 12 --enforce-eager')
    if not p: sys.exit('vLLM did not start')
    def ask(j):
        b = io.BytesIO(); cut(j).save(b, 'PNG'); t = time.time()
        body = {'model': 'patram', 'temperature': 0, 'max_tokens': j['max'], 'logprobs': True, 'messages': [{'role': 'user', 'content': [{'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()}}, {'type': 'text', 'text': j['prompt']}]}]}
        for k in range(3):
            try: d = json.load(urllib.request.urlopen(urllib.request.Request('http://localhost:8000/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=600)); break
            except Exception as e: err = e; time.sleep(3)
        else: return log('failed', j['id'], j['name'], repr(err)[:200])
        c = d['choices'][0]; save(j, c['message']['content'], [[x['token'], round(x['logprob'], 4)] for x in c['logprobs']['content']], time.time() - t, d['usage']['prompt_tokens'])
    t = time.time()
    with cf.ThreadPoolExecutor(16) as ex: list(ex.map(ask, jobs))
else:
    log(sh(f'{sys.executable} -m pip install -q transformers==4.57.6 accelerate bitsandbytes einops').stderr[-300:])
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig
    proc = AutoProcessor.from_pretrained(P, trust_remote_code=True)
    def worker(g):
        m = AutoModelForImageTextToText.from_pretrained(P, trust_remote_code=True, dtype=torch.float16, device_map={'': g}, quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_compute_dtype=torch.float16, llm_int8_skip_modules=['lm_head', 'vision_tower', 'adapter'])).eval(); log('loaded on', g)
        while True:
            with lock:
                if not queue: return
                j = queue.pop(0)
            text = proc.tokenizer.apply_chat_template([{'role': 'user', 'content': [{'type': 'image'}, {'type': 'text', 'text': j['prompt']}]}], tokenize=False, add_generation_prompt=True)
            x = proc(text=text, images=[cut(j)], return_tensors='pt').to(m.device); t = time.time()
            with torch.inference_mode(): o = m.generate(**x, max_new_tokens=j['max'], do_sample=False, output_scores=True, return_dict_in_generate=True)
            ids = o.sequences[0, x['input_ids'].shape[1]:].tolist(); lp = [[proc.tokenizer.decode([i]), round(float(torch.log_softmax(s[0].float(), -1)[i]), 4)] for s, i in zip(o.scores, ids)]
            save(j, proc.tokenizer.decode(ids, skip_special_tokens=True).strip(), lp, time.time() - t, x['input_ids'].shape[1])
    queue = list(jobs); t = time.time(); th = [threading.Thread(target=worker, args=(g,)) for g in range(2)]; [x.start() for x in th]; [x.join() for x in th]
chart(); dt = time.time() - t; log(f'{done[0]} answers in {dt:.0f}s = {done[0]*3600/dt:.0f} per hour')
json.dump(dict(mode=MODE, answers=done[0], seconds=round(dt, 1), gpu=sh('nvidia-smi -L').stdout), open('/kaggle/working/speed.json', 'w'))
