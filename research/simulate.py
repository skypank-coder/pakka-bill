"""Tests the checking rules without the model: takes true bills, corrupts the readings at random and counts what slips through."""
import collections, json, random, sys
sys.path.insert(0, '.')
from pakka.check import check_bill, rupees
from pakka.india import amount_words
r = random.Random(5); B = [json.loads(l) for l in open('data/bills.jsonl', encoding='utf-8')]


def slip(s, p):
    s = str(s)
    if r.random() > p or not any(c.isdigit() for c in s): return s
    i = r.choice([i for i, c in enumerate(s) if c.isdigit()]); return s[:i] + str((int(s[i]) + r.randint(1, 9)) % 10) + s[i + 1:]


for p in (0.0, .05, .15, .3):
    n = collections.Counter(); bad = []
    for b in B * 4:
        v, st = b['value'], b['state']; txt = lambda d: {'text': json.dumps(d), 'lp': [[json.dumps(d), -.01]]}
        def look(keys):
            d = dict(seller_gstin=v['seller_gstin'], invoice_no=v['invoice_no'], invoice_date='-'.join(v['date'].split('-')[::-1]), taxable_value=rupees(v['taxable']), cgst=rupees(b['cgst']) if b['cgst'] else None, sgst=rupees(b['sgst']) if b['sgst'] else None, igst=rupees(b['igst']) if b['igst'] else None, round_off=rupees(b['round_off']) if b['round_off'] else None, grand_total=rupees(v['total']))
            for f, k in (('seller_gstin', 'seller_gstin'), ('invoice_no', 'invoice_no'), ('date', 'invoice_date'), ('total', 'grand_total')):
                if st[f] == 'absent': d[k] = None
                if st[f] == 'unreadable': d[k] = 'unclear' if r.random() < .6 else slip(d[k], 1)
            return txt({k: slip(x, p) if x is not None else None for k, x in d.items() if k in keys})
        A = dict(full=look(('seller_gstin', 'invoice_no', 'invoice_date', 'taxable_value', 'cgst', 'sgst', 'igst', 'round_off', 'grand_total')), top=look(('seller_gstin', 'invoice_no', 'invoice_date')), bottom=look(('taxable_value', 'cgst', 'sgst', 'igst', 'round_off', 'grand_total')), words={'text': amount_words(b['words_total'])}, items={'text': json.dumps([float(slip(i / 100, p / 2)) for i in b['items']])})
        for f, o in check_bill(A).items():
            ok = o['value'] == v[f] and st[f] not in ('absent', 'conflict'); k = 'accept right' if o['status'] == 'accept' and ok else 'ACCEPT WRONG' if o['status'] == 'accept' else o['status']; n[k] += 1
            if k == 'ACCEPT WRONG': bad.append((b['id'], f, st[f], o['value'], v[f], o['why']))
    print(f'one slip in a reading with chance {p:.0%}:', dict(n)); [print('   ', x) for x in bad[:4]]
