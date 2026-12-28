"""Turns the two public benchmarks into the same shape as our own bills. Test splits only, never used to choose a setting.

CORD v2 (real shop receipts, CC BY 4.0): all 100 test receipts.      FATURA 2 (invoices in 50 layouts, CC BY 4.0): 200 test invoices.
"""
import io, json, os, pathlib, random, re, sys
import pandas as pd
from PIL import Image
sys.path.insert(0, '.')
from pakka.check import plain_money, norm_no
from pakka.india import to_date, words_to_paise
src = pathlib.Path(sys.argv[1]); out = pathlib.Path('data/public'); out.mkdir(parents=True, exist_ok=True); rows = []


def save(raw, name, longest):
    im = Image.open(io.BytesIO(raw)).convert('RGB'); im.thumbnail((longest, longest), Image.LANCZOS); im.save(out / f'{name}.jpg', quality=90)


d = pd.read_parquet(src / 'cord_test.parquet')
for i, r in d.iterrows():
    g = json.loads(r.ground_truth)['gt_parse']; one = lambda x: x[0] if isinstance(x, list) else x
    s, t = one(g.get('sub_total') or {}), one(g.get('total') or {}); get = lambda o, k: plain_money(one(o.get(k))) if o.get(k) else None
    save(r.image['bytes'], f'cord_{i:03d}', 1500)
    rows.append(dict(id=f'cord_{i:03d}', set='cord', split='test', kind='real photo', value=dict(total=get(t, 'total_price'), subtotal=get(s, 'subtotal_price'), tax=get(s, 'tax_price'), cash=get(t, 'cashprice'), change=get(t, 'changeprice'))))
d = pd.read_parquet(src / 'fatura.parquet'); pickd = random.Random(7).sample(range(len(d)), 200); odd = 0
for i in sorted(pickd):
    r = d.iloc[i]; run = {}
    for w, k in zip(r.tokens, r.ner_tags): run.setdefault(int(k), []).append(w)
    txt = {k: ' '.join(v) for k, v in run.items()}
    date = lambda s: to_date(m[0]) if (m := re.search(r'\d{1,2}-[A-Za-z]{3}-\d{4}', s or '')) else None
    tot = m[0] if (m := re.search(r'\d[\d,]*\.\d+|\d[\d,]*', re.sub(r'(?i)total', '', txt.get(1, '')))) else None
    no = re.sub(r'(?i)^\s*(invoice\s*(number|no\.?|#|id)?|inv\.?|#|no\.?)\s*[:#]*\s*(?=\S*\d)', '', txt.get(12, '')) or None
    words = words_to_paise(re.sub(r'(?i)total in words', '', re.sub(r'-\s+', '', txt.get(2, '')))) if 2 in txt else None
    v = dict(total=plain_money(tot) if tot else None, invoice_no=norm_no(no), date=date(txt.get(3)), due_date=date(txt.get(4))); odd += bool(words and v['total'] and words != v['total'])
    save(r.image['bytes'], f'fatura_{i:04d}', 1600); rows.append(dict(id=f'fatura_{i:04d}', set='fatura', split='test', kind='public invoice', value=v, words_total=words, raw_no=txt.get(12)))
open('data/public.jsonl', 'w', encoding='utf-8').write(''.join(json.dumps(r) + '\n' for r in rows))
print(len(rows), 'pages; words differ from figures in the labels on', odd)
