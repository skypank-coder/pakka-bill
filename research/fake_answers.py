"""Development only: made-up answers to lay out the app before the real run. Never used for any reported number."""
import json, random, sys
sys.path.insert(0, '.')
from pakka.check import rupees
from pakka.india import amount_words
r = random.Random(3); f = open('data/_fake_answers.jsonl', 'w', encoding='utf-8')
def slip(s, p):
    s = str(s)
    if r.random() > p or not any(c.isdigit() for c in s): return s
    i = r.choice([i for i, c in enumerate(s) if c.isdigit()]); return s[:i] + str((int(s[i]) + r.randint(1, 9)) % 10) + s[i + 1:]
for l in open('data/bills.jsonl', encoding='utf-8'):
    b = json.loads(l); v, st = b['value'], b['state']; p = {'clean': .01, 'worst': .35}.get(b['kind'], .08)
    full = dict(seller_gstin=v['seller_gstin'], invoice_no=v['invoice_no'], invoice_date='/'.join(v['date'].split('-')[::-1]), taxable_value=rupees(v['taxable']), cgst=rupees(b['cgst']) if b['cgst'] else None, sgst=rupees(b['sgst']) if b['sgst'] else None, igst=rupees(b['igst']) if b['igst'] else None, round_off=rupees(b['round_off']) if b['round_off'] else None, grand_total=rupees(v['total']))
    for a, k in (('seller_gstin',) * 2, ('invoice_no',) * 2, ('date', 'invoice_date'), ('total', 'grand_total')): full[k] = None if st[a] == 'absent' else 'unclear' if st[a] == 'unreadable' else full[k]
    look = lambda ks: json.dumps({k: slip(full[k], p) if full[k] else None for k in ks})
    A = dict(plain=look(full), full=look(full), top=look(('invoice_date', 'invoice_no', 'seller_gstin')), bottom=look(('grand_total', 'round_off', 'igst', 'sgst', 'cgst', 'taxable_value')), words=amount_words(b['words_total']), items=json.dumps([i / 100 for i in b['items']]))
    for n, t in A.items(): f.write(json.dumps(dict(id=b['id'], name=n, text=t, lp=[[t, -r.random() * .05]])) + '\n')
