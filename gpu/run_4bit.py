"""Asks the official Patram 1.5 weights every question in jobs.jsonl on one free 16 GB T4, with the weights in 4-bit.

  python gpu/run_4bit.py --jobs jobs.jsonl --pages pages --out answers.jsonl

Uses BharatGen's own model code. Several pages with the same question are read together. Every answer is saved at once with
its token probabilities, so a stopped run can go on where it was. Needs HF_TOKEN with access to the weights.
"""
import argparse, json, math, os, pathlib, random, time
from concurrent.futures import ThreadPoolExecutor
import torch
from PIL import Image
from huggingface_hub import snapshot_download
from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig, LogitsProcessor, LogitsProcessorList

T0 = time.time()
def log(*a): print(f'[{time.time() - T0:7.1f}s]', *a, flush=True)


class Sure(LogitsProcessor):
    """Remembers the probability of the token that greedy reading picks at each step."""
    def __init__(self): self.steps = []
    def __call__(self, ids, scores): self.steps.append(torch.log_softmax(scores.float(), -1).max(-1).values.cpu()); return scores


def crop(root, j):
    im = Image.open(root / j['img']).convert('RGB'); w, h = im.size; a, b, c, d = j['box']
    return im if (a, b, c, d) == (0, 0, 1, 1) else im.crop((int(a * w), int(b * h), int(c * w), int(d * h)))


def main():
    p = argparse.ArgumentParser(); p.add_argument('--jobs', default='jobs.jsonl'); p.add_argument('--pages', default='pages'); p.add_argument('--out', default='answers.jsonl'); p.add_argument('--batch', type=int, default=6, help='whole pages read together, close-ups go in larger batches'); p.add_argument('--limit', type=int, default=0, help='pages per test set, 0 for all')
    p.add_argument('--minutes', type=float, default=1e9); o = p.parse_args(); root, out = pathlib.Path(o.pages), pathlib.Path(o.out)
    jobs = [json.loads(l) for l in open(o.jobs, encoding='utf-8')]; jobs = [j for j in jobs if not (j['split'] == 'calibration' and j['name'] == 'plain')]  # settings never use the plain question
    have = {(r['id'], r['name']) for r in map(json.loads, open(out, encoding='utf-8'))} if out.exists() else set()
    order = {}; r = random.Random(5)
    for s in ('bill', 'cord', 'fatura'):  # pages in a fixed random order, so a part of a set is a fair sample of it
        ids = sorted({j['id'] for j in jobs if j['set'] == s}); r.shuffle(ids); order[s] = ids[:o.limit or None]
    todo = []
    for s, ids in order.items():
        by = {}; [by.setdefault(j['id'], []).append(j) for j in jobs if j['set'] == s]
        for k in range(0, len(ids), 24):  # blocks of 24 pages, and inside a block the same question about pages of similar shape
            block = [j for i in ids[k:k + 24] for j in by[i] if (j['id'], j['name']) not in have]
            for n in dict.fromkeys(j['name'] for j in block):
                same = sorted((j for j in block if j['name'] == n), key=lambda j: Image.open(root / j['img']).size); many = max(1, round(o.batch / max(.5, (same[0]['box'][3] - same[0]['box'][1])))) if same else 1; todo += [same[i:i + many] for i in range(0, len(same), many)]
    total = sum(map(len, todo)); log(f'{total} questions to go, {len(have)} already answered')
    path = snapshot_download('bharatgenai/Patram1.5-7B', local_dir='/tmp/patram', max_workers=8, token=os.environ['HF_TOKEN']); log('official weights ready')
    proc = AutoProcessor.from_pretrained(path, trust_remote_code=True); tok = proc.tokenizer; tok.padding_side = 'left'
    four = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_compute_dtype=torch.float16, llm_int8_skip_modules=['lm_head', 'vision_tower', 'adapter'])
    model = AutoModelForImageTextToText.from_pretrained(path, trust_remote_code=True, dtype=torch.float16, device_map={'': 0}, quantization_config=four).eval(); log('model loaded', f'{torch.cuda.memory_allocated() / 1e9:.1f} GB', model.config._attn_implementation)
    stop = model.generation_config.eos_token_id; stop = set(stop if isinstance(stop, list) else [stop]); f = open(out, 'a', encoding='utf-8'); n, t = 0, time.time()

    def ready(js):
        """Everything the processor can do before the GPU is free."""
        text = [tok.apply_chat_template([dict(role='user', content=[dict(type='image'), dict(type='text', text=j['prompt'])])], tokenize=False, add_generation_prompt=True) for j in js]
        t0 = time.time(); x = proc(text=text, images=[[crop(root, j)] for j in js], return_tensors='pt', padding=True); spent['picture'] += time.time() - t0
        return {k: v.half() if v.is_floating_point() else v for k, v in x.items()}

    def read(js, x):
        torch.cuda.empty_cache(); x = {k: v.to(0) for k, v in x.items()}; s = Sure(); t0 = time.time()
        with torch.inference_mode(): y = model.generate(**x, max_new_tokens=max(j['max'] for j in js), do_sample=False, logits_processor=LogitsProcessorList([s]))
        spent['gpu'] += time.time() - t0; spent['steps'] += len(s.steps); sec = (time.time() - t0) / len(js); y = y[:, x['input_ids'].shape[1]:].tolist(); made = []
        for i, (j, ids) in enumerate(zip(js, y)):
            end = next((k for k, v in enumerate(ids) if v in stop), len(ids)); lp = [float(q[i]) for q in s.steps[:end]]
            if any(math.isnan(q) for q in lp): raise FloatingPointError('not a number in ' + j['id'])
            made.append(dict(id=j['id'], name=j['name'], text=tok.decode(ids[:end], skip_special_tokens=True).strip(), lp=[[tok.decode([v]), round(q, 4)] for v, q in zip(ids[:end], lp)], sec=round(sec, 2), tokens_in=int(x['attention_mask'][i].sum()), cut=end == len(ids)))
        return made

    def safe(js, x=None):
        try: return read(js, x or ready(js))
        except torch.cuda.OutOfMemoryError: x = None
        torch.cuda.empty_cache(); spent['split'] += 1
        if len(js) == 1: log('too large', js[0]['id'], js[0]['name']); return []
        return safe(js[:len(js) // 2]) + safe(js[len(js) // 2:])

    spent = dict(picture=0.0, gpu=0.0, steps=0, split=0); helper = ThreadPoolExecutor(1); coming = helper.submit(ready, todo[0]) if todo else None
    for k, js in enumerate(todo):
        x = coming.result(); coming = helper.submit(ready, todo[k + 1]) if k + 1 < len(todo) else None
        for r in safe(js, x): f.write(json.dumps(r, ensure_ascii=False) + '\n'); n += 1
        f.flush(); s = time.time() - t
        if k < 8 or k % 20 == 0: log(f'{n}/{total}, {s / max(n, 1):.1f}s each, {(total - n) * s / max(n, 1) / 60:.0f} min left; pictures {spent["picture"]:.0f}s, GPU {spent["gpu"]:.0f}s, {spent["steps"]} steps, {spent["split"]} splits;', js[-1]['id'], js[-1]['name'], len(js), 'together;', r['text'][:120].replace('\n', ' '))
        if s > o.minutes * 60: log('time is up'); break
    s = time.time() - t; log(f'{n} answers in {s:.0f}s'); out.with_name('speed.json').write_text(json.dumps(dict(mode='4-bit, BharatGen model code', answers=n, seconds=round(s), gpu=torch.cuda.get_device_name(0))))


if __name__ == '__main__': main()
