"""Asks Patram 1.5 the five questions about one page. Two ways to run it, same answers format:
  Local(...)   loads the weights with Transformers, 16-bit on a 20 GB GPU or 4-bit on a free 16 GB one
  Server(...)  talks to a vLLM server started with the script that ships with the weights"""
import base64, io, json, math, os, urllib.request
from PIL import Image
from .prompts import SETS

MODEL = 'bharatgenai/Patram1.5-7B'


def cut(im, box):
    w, h = im.size
    return im if tuple(box) == (0, 0, 1, 1) else im.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)))


class Server:
    def __init__(self, url='http://localhost:8000', name='patram'): self.url, self.name = url.rstrip('/'), name

    def ask(self, im, prompt, longest):
        b = io.BytesIO(); im.save(b, 'PNG'); url = 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()
        body = dict(model=self.name, temperature=0, max_tokens=longest, logprobs=True, messages=[dict(role='user', content=[dict(type='image_url', image_url=dict(url=url)), dict(type='text', text=prompt)])])
        d = json.load(urllib.request.urlopen(urllib.request.Request(self.url + '/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=600))['choices'][0]
        return dict(text=d['message']['content'], lp=[[x['token'], x['logprob']] for x in d['logprobs']['content']])


class Local:
    def __init__(self, model=MODEL, bits=16, device='cuda:0', token=None):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig
        token = ''.join((token or os.environ.get('HF_TOKEN') or '').split()) or None; self.torch = torch
        half = torch.bfloat16 if torch.cuda.is_bf16_supported(including_emulation=False) else torch.float16
        quant = dict(quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_compute_dtype=half, llm_int8_skip_modules=['lm_head', 'vision_tower', 'adapter'])) if bits == 4 else {}
        self.proc = AutoProcessor.from_pretrained(model, trust_remote_code=True, token=token)
        self.model = AutoModelForImageTextToText.from_pretrained(model, trust_remote_code=True, dtype=half, device_map={'': device}, token=token, **quant).eval()

    def ask(self, im, prompt, longest):
        t = self.torch; tok = self.proc.tokenizer
        text = tok.apply_chat_template([dict(role='user', content=[dict(type='image'), dict(type='text', text=prompt)])], tokenize=False, add_generation_prompt=True)
        x = self.proc(text=text, images=[im], return_tensors='pt').to(self.model.device)
        with t.inference_mode(): o = self.model.generate(**x, max_new_tokens=longest, do_sample=False, output_scores=True, return_dict_in_generate=True)
        ids = o.sequences[0, x['input_ids'].shape[1]:].tolist()
        return dict(text=tok.decode(ids, skip_special_tokens=True).strip(), lp=[[tok.decode([i]), float(t.log_softmax(s[0].float(), -1)[i])] for s, i in zip(o.scores, ids)])


def read_page(engine, image, kind='bill', longest_side=1600):
    im = (image if isinstance(image, Image.Image) else Image.open(image)).convert('RGB')
    if max(im.size) > longest_side: im = im.copy(); im.thumbnail((longest_side, longest_side), Image.LANCZOS)
    return {name: engine.ask(cut(im, box), prompt, longest) for name, box, prompt, longest in SETS[kind] if name != 'plain'}
