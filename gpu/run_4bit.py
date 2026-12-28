"""Asks the official Patram 1.5 weights every question in jobs.jsonl on one free 16 GB T4, with the weights in 4-bit.

  python gpu/run_4bit.py --jobs jobs.jsonl --pages pages --out answers.jsonl

Uses BharatGen's own model code. Several pages are read together, and Patram looks at each picture once: its memory of the page
is kept while the question changes. Every answer is saved with its token probabilities, so a stopped run can go on where it was. Needs HF_TOKEN with access to the weights.
"""
import argparse, json, math, os, pathlib, random, time
from concurrent.futures import ThreadPoolExecutor
import torch
from PIL import Image
from huggingface_hub import snapshot_download
from transformers import cache_utils
from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig, LogitsProcessor, LogitsProcessorList

T0 = time.time()
def log(*a): print(f'[{time.time() - T0:7.1f}s]', *a, flush=True)


class Sure(LogitsProcessor):
    """Remembers the probability of the token that greedy reading picks at each step."""
    def __init__(self): self.steps = []
    def __call__(self, ids, scores): self.steps.append(torch.log_softmax(scores.float(), -1).max(-1).values.cpu()); return scores


def keep_room(spare=240):
    """The library copies the model's whole memory of the page for every new token. Here each layer gets a buffer with spare
    room and new tokens are written behind the old ones, which gives the same answers in less time."""
    def grow(layer, name, new):
        old = getattr(layer, name); n = old.shape[-2] if old.dim() == 4 else 0; need = n + new.shape[-2]; buf = getattr(layer, name + '_buf', None)
        if buf is None or buf.shape[-2] < need or buf.shape[0] != new.shape[0]:
            buf = new.new_empty((*new.shape[:2], need + spare, new.shape[-1])); setattr(layer, name + '_buf', buf)
            if n: buf[:, :, :n] = old
        buf[:, :, n:need] = new; setattr(layer, name, buf[:, :, :need]); return getattr(layer, name)

    def update(layer, k, v, cache_kwargs=None):
        if not layer.is_initialized: layer.lazy_initialization(k)
        return grow(layer, 'keys', k), grow(layer, 'values', v)
    plain, slide = update, cache_utils.DynamicSlidingWindowLayer.update

    def update_sliding(layer, k, v, cache_kwargs=None):
        if layer.cumulative_length + k.shape[-2] >= layer.sliding_window: layer.keys_buf = layer.values_buf = None; return slide(layer, k, v, cache_kwargs)
        layer.cumulative_length += k.shape[-2]; return plain(layer, k, v)
    cache_utils.DynamicLayer.update, cache_utils.DynamicSlidingWindowLayer.update = update, update_sliding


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
            alike = {}  # pages that still need the same questions about the same part of the page
            for i in dict.fromkeys(j['id'] for j in block):
                for box in dict.fromkeys(tuple(j['box']) for j in block if j['id'] == i): js = [j for j in block if j['id'] == i and tuple(j['box']) == box]; alike.setdefault((box, tuple(j['name'] for j in js)), []).append(js)
            for (box, _), g in alike.items():
                g.sort(key=lambda js: Image.open(root / js[0]['img']).size); many = o.batch if box == (0, 0, 1, 1) else max(1, int(.9 * o.batch / (box[3] - box[1]))); todo += [g[i:i + many] for i in range(0, len(g), many)]
    total = sum(len(js) for g in todo for js in g); log(f'{total} questions to go, {len(have)} already answered')
    keep_room()
    path = '/tmp/patram'  # kept between runs on the same machine
    if len(list(pathlib.Path(path).glob('*.safetensors'))) < 3: snapshot_download('bharatgenai/Patram1.5-7B', local_dir=path, max_workers=8, token=os.environ['HF_TOKEN'])
    log('official weights ready')
    proc = AutoProcessor.from_pretrained(path, trust_remote_code=True); tok = proc.tokenizer; tok.padding_side = 'left'
    four = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_compute_dtype=torch.float16, llm_int8_skip_modules=['lm_head', 'vision_tower', 'adapter'])
    model = AutoModelForImageTextToText.from_pretrained(path, trust_remote_code=True, dtype=torch.float16, device_map={'': 0}, quantization_config=four).eval(); log('model loaded', f'{torch.cuda.memory_allocated() / 1e9:.1f} GB', model.config._attn_implementation)
    stop = model.generation_config.eos_token_id; stop = set(stop if isinstance(stop, list) else [stop]); f = open(out, 'a', encoding='utf-8'); n, t = 0, time.time()

    def ready(g):
        """Everything the processor can do before the GPU is free. g holds, for each page, its questions in the same order."""
        t0 = time.time(); ims = [[crop(root, js[0])] for js in g]; ask = lambda j: tok.apply_chat_template([dict(role='user', content=[dict(type='image'), dict(type='text', text=j['prompt'])])], tokenize=False, add_generation_prompt=True)
        X = [proc(text=[ask(js[k]) for js in g], images=ims, return_tensors='pt', padding=True) for k in range(len(g[0]))]; spent['picture'] += time.time() - t0
        return [{k: v.half() if v.is_floating_point() else v for k, v in x.items() if i == 0 or k in ('input_ids', 'attention_mask')} for i, x in enumerate(X)], X

    def read(g, X):
        """Asks every question about these pages. From the second question on, only the words of the question are new."""
        torch.cuda.empty_cache(); made, memory = [], None; X, whole = X
        for k, x in enumerate(X):
            ids, keep = x['input_ids'], 0
            if memory is not None:
                last = X[k - 1]['input_ids']; w = min(ids.shape[1], last.shape[1]); same = (ids[:, :w] == last[:, :w]).all(0).long().cumprod(0).sum().item()
                try: memory.crop(same); keep = same
                except ValueError: memory, x = None, {a: b.half() if b.is_floating_point() else b for a, b in whole[k].items()}  # page too long for its memory to be cut back
            x = {a: b.to(0) for a, b in x.items()}; s = Sure(); t0 = time.time(); more = dict(past_key_values=memory) if keep else {}
            with torch.inference_mode(): y = model.generate(**x, **more, max_new_tokens=max(js[k]['max'] for js in g), do_sample=False, return_dict_in_generate=True, logits_processor=LogitsProcessorList([s]))
            memory = y.past_key_values; spent['gpu'] += time.time() - t0; spent['steps'] += len(s.steps); sec = (time.time() - t0) / len(g); y = y.sequences[:, ids.shape[1]:].tolist()
            for i, (js, out_ids) in enumerate(zip(g, y)):
                end = next((n for n, v in enumerate(out_ids) if v in stop), len(out_ids)); lp = [float(q[i]) for q in s.steps[:end]]; j = js[k]
                if any(math.isnan(q) for q in lp): raise FloatingPointError('not a number in ' + j['id'])
                made.append(dict(id=j['id'], name=j['name'], text=tok.decode(out_ids[:end], skip_special_tokens=True).strip(), lp=[[tok.decode([v]), round(q, 4)] for v, q in zip(out_ids[:end], lp)], sec=round(sec, 2), tokens_in=int(x['attention_mask'][i].sum()), cut=end == len(out_ids)))
        return made

    def safe(g, X=None):
        try: return read(g, X or ready(g))
        except torch.cuda.OutOfMemoryError: X = None
        torch.cuda.empty_cache(); spent['split'] += 1
        if len(g) == 1: log('too large', g[0][0]['id'], g[0][0]['name']); return []
        return safe(g[:len(g) // 2]) + safe(g[len(g) // 2:])

    spent = dict(picture=0.0, gpu=0.0, steps=0, split=0); helper = ThreadPoolExecutor(1); coming = helper.submit(ready, todo[0]) if todo else None
    for k, g in enumerate(todo):
        X = coming.result(); coming = helper.submit(ready, todo[k + 1]) if k + 1 < len(todo) else None
        for r in safe(g, X): f.write(json.dumps(r, ensure_ascii=False) + '\n'); n += 1
        f.flush(); s = time.time() - t
        if k < 8 or k % 10 == 0: log(f'{n}/{total}, {s / max(n, 1):.1f}s each, {(total - n) * s / max(n, 1) / 60:.0f} min left; pictures {spent["picture"]:.0f}s, GPU {spent["gpu"]:.0f}s, {spent["steps"]} steps, {spent["split"]} splits;', f'{len(g)} pages x {len(g[0])};', r['id'], r['name'], r['text'][:90].replace('\n', ' '))
        if s > o.minutes * 60: log('time is up'); break
    s = time.time() - t; log(f'{n} answers in {s:.0f}s'); out.with_name('speed.json').write_text(json.dumps(dict(mode='4-bit, BharatGen model code', answers=n, seconds=round(s), gpu=torch.cuda.get_device_name(0))))


if __name__ == '__main__': main()
