"""python evaluate.py            scores every system on every test set from the saved Patram answers and prints the results
No GPU needed. The answers come from kaggle/run/run.py on the official bharatgenai/Patram1.5-7B weights."""
import collections, json, math, pathlib, random, sys
from pakka.check import CHECK, UNCLEAR, clean_gstin, confidence, norm_no, pick, plain_money, to_paise
from pakka.india import to_date
from pakka.prompts import SETS

TARGET = 0.01  # a wrong value may slip through at most once in a hundred accepted values
KEYS = {'bill': dict(seller_gstin=(('seller_gstin', 'gstin'), clean_gstin), invoice_no=(('invoice_no', 'invoice_number'), norm_no), date=(('invoice_date', 'date'), to_date), taxable=(('taxable_value', 'taxable_amount'), to_paise), tax=None, total=(('grand_total', 'total', 'total_amount'), to_paise)),
        'cord': dict(total=(('total',), plain_money), subtotal=(('subtotal',), plain_money), tax=(('tax',), plain_money), cash=(('cash_paid', 'cash'), plain_money), change=(('change',), plain_money)),
        'fatura': dict(total=(('total',), plain_money), invoice_no=(('invoice_no', 'invoice_number'), norm_no), date=(('invoice_date', 'date'), to_date), due_date=(('due_date',), to_date))}


def one_read(ans, kind, field):
    """Value and confidence when a single answer is taken as it is."""
    if field == 'tax' and kind == 'bill':
        v = [pick(ans, k) for k in ('cgst', 'sgst', 'igst')]; got = [x for x in v if x not in (None, UNCLEAR)]; p = [to_paise(x) for x in got]
        return (None if not got or None in p or UNCLEAR in v else sum(p)), min([confidence(ans, x) for x in got] or [0.0])
    names, f = KEYS[kind][field]; v = pick(ans, *names)
    return (None if v in (None, UNCLEAR) else f(v)), confidence(ans, v) if v not in (None, UNCLEAR) else 0.0


def load(answers='data/answers.jsonl'):
    """Pages with every question answered. The plain question is only needed on test pages, no setting uses it."""
    A = collections.defaultdict(dict)
    for l in open(answers, encoding='utf-8'):
        r = json.loads(l); A[r['id']][r['name']] = r
    T = [json.loads(l) for f in ('data/bills.jsonl', 'data/public.jsonl') for l in open(f, encoding='utf-8')]
    seen = set(json.loads(pathlib.Path('data/seen.json').read_text(encoding='utf-8'))['pages'])  # looked at before the rules were frozen
    D = [dict(t, set=t.get('set', 'bill'), a=A[t['id']]) for t in T if t['id'] in A and t['id'] not in seen]
    full = [d for d in D if {n for n, *_ in SETS[d['set']]} - ({'plain'} if d['split'] == 'calibration' else set()) <= set(d['a'])]
    if len(full) < len(D): print(f'{len(D) - len(full)} pages left out because the run stopped before all their questions were answered')
    return full


def judge(t, f, value):
    """right, wrong, or None when the public label is blank and nothing can be said"""
    want, state = t['value'].get(f), t.get('state', {}).get(f, 'ok')
    if want is None: return None
    return state not in ('absent', 'conflict') and value == want


def rows(docs, system, cut=None):
    """One row per value: (doc, field, accepted?, right?, score for ranking)"""
    for t in docs:
        k = t['set']; o = CHECK[k](t['a'], cut if system == 'pakka' else None) if system == 'pakka' else None
        for f in KEYS[k]:
            if t['value'].get(f) is None: continue
            if system == 'pakka':
                r = o[f]; tier = 2 if r['proofs'] else 1; yield t, f, r['status'] == 'accept', judge(t, f, r['value']), (r['status'] == 'accept') * 10 + tier + r['confidence'], r['status']; continue
            if system in ('plain', 'careful', 'sure'):
                v, c = one_read(t['a'].get('plain' if system == 'plain' else 'full'), k, f)
                yield t, f, v is not None and (system != 'sure' or c >= cut), judge(t, f, v), c if v is not None else -1, 'accept' if v is not None else 'abstain'; continue
            near = {'bill': 'top' if f in ('seller_gstin', 'invoice_no', 'date') else 'bottom', 'cord': 'bottom', 'fatura': 'bottom' if f == 'total' else 'top'}[k]
            v, c = one_read(t['a'].get('full'), k, f); w, d = one_read(t['a'].get(near), k, f)
            yield t, f, v is not None and v == w, judge(t, f, v), (v == w) + min(c, d) if v is not None else -1, 'accept' if v is not None and v == w else 'review'


def beta_high(k, n, a=.05):
    """Exact 95% upper limit for a rate seen k times in n"""
    lo, hi = k / max(n, 1), 1.0
    if n == 0: return 1.0
    for _ in range(60):
        p = (lo + hi) / 2; s = 0.0
        for i in range(k + 1): s += math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(max(p, 1e-300)) + (n - i) * math.log(max(1 - p, 1e-300)))
        lo, hi = (p, hi) if s > a else (lo, p)
    return hi


def score(R):
    R = list(R); acc = [r for r in R if r[2]]; wrong = sum(not r[3] for r in acc); bills = collections.defaultdict(list)
    for r in R: bills[r[0]['id']].append(r)
    straight = [b for b in bills.values() if all(x[2] or x[5] == 'abstain' for x in b)]
    return dict(values=len(R), accepted=len(acc), share=len(acc) / max(len(R), 1), wrong=wrong, wrong_rate=wrong / max(len(acc), 1), wrong_high=beta_high(wrong, len(acc)), right=len(acc) - wrong, bills=len(bills), bills_with_wrong=sum(any(x[2] and not x[3] for x in b) for b in bills.values()), hands_free=len(straight), absent=sum(r[0].get('state', {}).get(r[1]) == 'absent' for r in R),
                absent_found=sum(r[5] == 'abstain' and r[0].get('state', {}).get(r[1]) == 'absent' for r in R), missed=sum(r[5] == 'abstain' and r[0].get('state', {}).get(r[1], 'absent') != 'absent' for r in R))


def tune(docs):
    """Chooses, on the calibration bills only, the lowest token probability that keeps slips under the target."""
    def lowest(rs):
        rs = sorted(rs, key=lambda x: -x[0]); best, bad = 1.01, 0
        for i, (c, ok) in enumerate(rs, 1):
            bad += not ok
            if bad / i <= TARGET and (i == len(rs) or rs[i][0] < c): best = c
        return best
    single = lowest([(c, ok) for t, f, a, ok, c, _ in rows(docs, 'careful') if a])
    floors = {}
    for f in ('invoice_no', 'date'):  # the two values with no proof on the page
        got = [(o['confidence'], judge(t, f, o['value'])) for t in docs for o in [CHECK['bill'](t['a'], {f: 0.0})[f]] if o['status'] == 'accept']; floors[f] = round(max(.5, min(lowest(got), .995)), 4)
    return single, floors


def curve(R):
    """Wrong share among accepted values as more and more values are accepted, best first."""
    R = sorted(R, key=lambda r: -r[4]); out, bad = [], 0
    for i, r in enumerate(R, 1):
        if r[4] < 0: break
        bad += not r[3]
        if i % max(1, len(R) // 120) == 0: out.append((round(i / len(R), 4), round(bad / i, 5)))
    return out


NAMES = dict(plain='Patram, asked plainly', careful='Patram, told it may say "unclear"', sure='Patram, only when its own confidence is high', agree='Patram asked twice, both must match', pakka='Pakka Bill')


def main():
    D = load(); cal = [d for d in D if d['split'] == 'calibration']; single, floors = tune(cal); out = dict(target=TARGET, floors=floors, confidence_cut=single, sets={}, kinds={}, curves={})
    print(f'Settings chosen on {len(cal)} calibration bills: own confidence >= {single:.4f}, floors {floors}\n')
    for s, title in (('bill', 'Our stress test: fictional GST bills'), ('fatura', 'Public: FATURA invoices'), ('cord', 'Public: CORD receipts (real photos)')):
        docs = [d for d in D if d['set'] == s and d['split'] == 'test']
        if not docs: continue
        print(f'{title}, {len(docs)} pages\n{"":46}{"accepted":>10}{"wrong among them":>18}{"95% limit":>11}{"pages with a slip":>19}'); out['sets'][s] = {}
        for y in NAMES:
            R = list(rows(docs, y, {'sure': single, 'pakka': floors}.get(y))); m = score(R); out['sets'][s][y] = m; out['curves'].setdefault(s, {})[y] = curve(R)
            print(f'{NAMES[y]:46}{m["share"]:10.1%}{m["wrong"]:9} ={m["wrong_rate"]:7.2%}{m["wrong_high"]:11.2%}{m["bills_with_wrong"]:11} of {m["bills"]}')
        if s == 'bill': m = out['sets'][s]['pakka']; print(f'Pakka Bill says "not on this bill" for {m["absent_found"]} of the {m["absent"]} values that are missing, and wrongly for {m["missed"]} that is there')
        print()
    docs = [d for d in D if d['set'] == 'bill' and d['split'] == 'test']; print(f'By kind of bill{"":18}{"plain: wrong":>14}{"Pakka: accepted":>17}{"wrong":>7}')
    for k in dict.fromkeys(d['kind'] for d in docs):
        q = [d for d in docs if d['kind'] == k]; a, b = score(rows(q, 'plain')), score(rows(q, 'pakka', floors)); out['kinds'][k] = dict(pages=len(q), plain=a, pakka=b); print(f'{k:33}{a["wrong"]:9} /{a["accepted"]:4}{b["share"]:17.1%}{b["wrong"]:7}')
    for u in (False, True):
        q = [d for d in docs if d['unseen_layout'] == u]; m = score(rows(q, 'pakka', floors)); out['kinds']['new layouts' if u else 'known layouts'] = dict(pages=len(q), pakka=m); print(f'{"layouts never used for settings" if u else "layouts used for settings":33}{"":14}{m["share"]:17.1%}{m["wrong"]:7}')
    pathlib.Path('data/results.json').write_text(json.dumps(out, indent=1)); print('\nSaved data/results.json')


if __name__ == '__main__': main()
