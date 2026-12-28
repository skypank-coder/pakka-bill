"""Decides, value by value, whether a bill can go straight into the books.

Every value ends with one of three answers:
  accept   two separate readings agree, and where the page carries its own proof, the proof holds
  review   something disagrees or cannot be proved, with the reason written out
  abstain  the page does not show the value
"""
import json, math, re
from .india import clean_gstin, gstin_ok, gstin_repair, to_date, to_paise, words_to_paise

UNCLEAR = 'unclear'


def parse_json(text):
    """The first JSON value in an answer, even if the model wrapped it in words or a code block."""
    for m in re.finditer(r'[\[{]', text or ''):
        try:
            return json.JSONDecoder().raw_decode(text[m.start():])[0]
        except ValueError:
            continue
    return None


def confidence(answer, value):
    """Lowest token probability inside the place where `value` was written."""
    text, probs = answer.get('text', ''), answer.get('lp')
    if not probs or value in (None, ''):
        return 0.0
    spot = text.find(str(value)); at, low = 0, 0.0
    if spot < 0:
        return math.exp(min(p for _, p in probs))
    for piece, p in probs:
        if at < spot + len(str(value)) and at + len(piece) > spot:
            low = min(low, p)
        at += len(piece)
    return math.exp(low)


def pick(answer, *names):
    data = parse_json((answer or {}).get('text'))
    if isinstance(data, list) and data and isinstance(data[0], dict):
        data = data[0]
    if not isinstance(data, dict):
        return None
    flat = {}
    def walk(d):
        for k, v in d.items():
            if isinstance(v, dict): walk(v)
            else: flat.setdefault(re.sub(r'[^a-z]', '', str(k).lower()), v)
    walk(data)
    for n in names:
        v = flat.get(re.sub(r'[^a-z]', '', n))
        if v is not None and str(v).strip().lower() not in ('', 'null', 'none', 'n/a', 'na', 'not found', 'not available', '-'):
            return UNCLEAR if 'unclear' in str(v).lower() or 'illegible' in str(v).lower() or 'unreadable' in str(v).lower() else v
    return None


def norm_no(v):
    return re.sub(r'\s+', '', str(v)).upper().strip('.:#') if v is not None else None


def result(status, value, why, proofs=(), conf=0.0, seen=None):
    return dict(status=status, value=value, why=why, proofs=list(proofs), confidence=round(conf, 4), readings=seen or {})


def settle(reads, proofs, clash, show, conf, need, floor, overrule=9):
    """reads: values from separate looks at the page. proofs: {name: value} the page itself supplies. clash: a contradiction in words, or ''.
    overrule: how many proofs it takes to settle a disagreement between the two looks."""
    seen = {k: (v if v in (None, UNCLEAR) else show(v)) for k, v in reads.items()}
    got = [v for v in reads.values() if v not in (None, UNCLEAR)]
    votes = {}
    for v in got: votes.setdefault(v, []).append('reading')
    for name, v in proofs.items():
        if v is not None: votes.setdefault(v, []).append(name)
    if clash:
        return result('review', got[0] if got else None, clash, conf=conf, seen=seen)
    if not votes:
        blank = [v for v in reads.values() if v is None]
        return result('abstain', None, 'The page does not show this.', conf=conf, seen=seen) if len(blank) == len(reads) else result('review', None, 'It is on the page but cannot be read.', conf=conf, seen=seen)
    best = max(votes, key=lambda v: (len(set(votes[v])), len(votes[v]))); kinds = [k for k in votes[best] if k != 'reading']; n = votes[best].count('reading')
    others = [show(v) for v in votes if v != best]
    if others and n and len(kinds) >= overrule and all(votes[v] == ['reading'] for v in votes if v != best):
        return result('accept', best, f'One look slipped and read {others[0]}, but ' + ' and '.join(kinds) + '.', kinds, conf, seen)
    if others:
        return result('review', best, f'One look says {show(best)}, another says {others[0]}.', kinds, conf, seen)
    if n >= 2 and kinds:
        return result('accept', best, 'Read twice with the same answer, and ' + ' and '.join(kinds) + '.', kinds, max(conf, .5), seen)
    if n == 1 and len(kinds) >= 1 or len(kinds) >= 2:
        return result('accept' if len(kinds) >= 2 or conf >= floor else 'review', best, ('Hard to read, but ' if n == 0 else 'Read once, and ') + ' and '.join(kinds) + '.', kinds, conf, seen)
    if n >= 2:
        if need: return result('review', best, need, kinds, conf, seen)
        return result('accept', best, 'Read twice with the same answer.', kinds, conf, seen) if conf >= floor else result('review', best, 'Both looks agree, but the model was unsure of a character.', kinds, conf, seen)
    return result('review', best, 'Only one look could read this.', kinds, conf, seen)


def rupees(p):
    from .india import re as _r
    s = f'{abs(p) // 100}'; tail = s[-3:]; head = s[:-3]
    while len(head) > 2: tail = head[-2:] + ',' + tail; head = head[:-2]
    return ('-' if p < 0 else '') + (head + ',' if head else '') + tail + f'.{abs(p) % 100:02d}'


RATES = (0.25, 3, 5, 12, 18, 28, 40)  # GST rates in use for goods and services
FLOOR = {'seller_gstin': .5, 'invoice_no': .9, 'date': .9, 'taxable': .5, 'tax': .5, 'total': .5}


def check_bill(a, floor=None):
    """a: {'full': {'text':..., 'lp': [[piece, logprob], ...]}, 'top': ..., 'bottom': ..., 'words': ..., 'items': ...}"""
    fl = {**FLOOR, **(floor or {})}; F, T, B = a.get('full'), a.get('top'), a.get('bottom')
    raw = {k: (pick(F, *n), pick(s, *n)) for k, n, s in [('seller_gstin', ('seller_gstin',), T), ('invoice_no', ('invoice_no', 'invoice_number'), T), ('date', ('invoice_date', 'date'), T),
           ('taxable', ('taxable_value',), B), ('cgst', ('cgst',), B), ('sgst', ('sgst',), B), ('igst', ('igst',), B), ('round', ('round_off',), B), ('total', ('grand_total', 'total'), B)]}
    src = {k: (F, T if k in ('seller_gstin', 'invoice_no', 'date') else B) for k in raw}
    conf = {k: min([confidence(s, v) for s, v in zip(src[k], raw[k]) if v not in (None, UNCLEAR) and s] or [0.0]) for k in raw}
    def norm(k, f): return {n: (v if v in (None, UNCLEAR) else (f(v) if f(v) is not None else UNCLEAR)) for n, v in zip(('whole page', 'close-up'), raw[k])}
    money = {k: norm(k, to_paise) for k in ('taxable', 'cgst', 'sgst', 'igst', 'round', 'total')}
    for look in ('whole page', 'close-up'):  # a bill has CGST and SGST, or IGST, never all three, so an IGST that repeats them is a slip
        c, i = money['cgst'][look], money['igst'][look]
        if c not in (None, UNCLEAR, 0) and c == money['sgst'][look] == i: money['igst'][look] = None
    out = {}
    # GSTIN carries a check letter, and its format tells a zero from the letter O
    g, asread = norm('seller_gstin', gstin_repair), norm('seller_gstin', clean_gstin); vals = {v for v in g.values() if v not in (None, UNCLEAR)}; good = [v for v in vals if gstin_ok(v)]
    clash = '' if not vals or good else 'The GSTIN on the page fails its own check letter, so a character is wrong.'
    out['seller_gstin'] = settle({k: v for k, v in g.items()}, {'its check letter is right': good[0]} if len(good) == 1 else {}, clash, str, conf['seller_gstin'], '', fl['seller_gstin'], 1)
    if out['seller_gstin']['status'] == 'accept' and g != asread: out['seller_gstin']['why'] += ' A letter and a digit that look alike were mixed up, and the format of a GSTIN shows which is which.'
    out['seller_gstin']['readings'] = asread
    numbers = norm('invoice_no', norm_no); odd = [v for v in numbers.values() if v not in (None, UNCLEAR) and not re.fullmatch(r'[A-Z0-9/-]{1,16}', v)]  # rule 46(b) of the CGST Rules
    out['invoice_no'] = settle(numbers, {}, f'A GST invoice number has at most 16 letters, digits, - and /, so {odd[0]} cannot be all of it.' if odd else '', str, conf['invoice_no'], '', fl['invoice_no'])
    days = norm('date', to_date); early = any(d not in (None, UNCLEAR) and d < '2017-07-01' for d in days.values())
    out['date'] = settle(days, {}, 'This date is before July 2017, when GST began.' if early else '', str, conf['date'], '', fl['date'])
    # Sums: every reading of the block is tried, and a sum only counts when it closes exactly
    items = parse_json((a.get('items') or {}).get('text')); items = [to_paise(i) for i in items] if isinstance(items, list) and items and all(not isinstance(i, (dict, list)) for i in items) else []
    isum = sum(items) if items and None not in items else None
    words = words_to_paise((a.get('words') or {}).get('text')) if (a.get('words') or {}).get('text', '').strip().upper() not in ('NONE', '') else None
    def options(k, blank=0): return {blank if v is None else v for v in money[k].values() if v != UNCLEAR} or {blank}
    sums = {}
    for t in {v for v in money['taxable'].values() if v not in (None, UNCLEAR)} | ({isum} if isum else set()):
        for c in options('cgst'):
            for s in options('sgst'):
                for i in options('igst'):
                    for r in options('round') | {-x for x in options('round')}:
                        if (c == s and not i) or (i and not c and not s): sums.setdefault(t + c + s + i + r, (t, c + s + i))
    figs = {v for v in money['total'].values() if v not in (None, UNCLEAR)}
    # Without a printed round-off, a bill may still be rounded to the nearest rupee
    closes = [v for v in sums if v in figs or v == words]
    if not closes and all(v is None for v in money['round'].values()):
        closes = [v for v in figs | ({words} if words else set()) if any(abs(v - s) <= 50 for s in sums)]
    clash = ''
    if words and figs and words not in figs and len(figs) == 1: clash = f'The figures say {rupees(min(figs))} but the words say {rupees(words)}.'
    elif figs and not closes and sums and len(figs) == 1 and all(v not in (None, UNCLEAR) for v in money['taxable'].values()): clash = f'The amounts on the bill add up to {rupees(min(sums, key=lambda s: abs(s - min(figs))))}, not {rupees(min(figs))}.'
    proofs = {'the amount in words matches': words, 'the bill adds up to it': closes[0] if len(closes) == 1 else None}
    out['total'] = settle(money['total'], proofs, clash, rupees, conf['total'], '', fl['total'], 2)
    won = out['total']['status'] == 'accept' and sums.get(out['total']['value'])  # exact sums only, a rounded one proves the total but not its parts
    tx = {}
    for i, name in enumerate(('whole page', 'close-up')):
        three = [list(money[k].values())[i] for k in ('cgst', 'sgst', 'igst')]; tx[name] = UNCLEAR if UNCLEAR in three else None if all(v is None for v in three) else sum(v or 0 for v in three)
    # GST has fixed rates. Tax that is one of them, exact to the paisa, proves the tax and the value it was worked out from
    split = {name: money['cgst'][name] not in (None, UNCLEAR, 0) and money['cgst'][name] == money['sgst'][name] for name in tx}
    fits = lambda t, x, r, halves: abs(x / 2 - t * r / 200) <= .5 if halves else abs(x - t * r / 100) <= .5
    pairs = list({(t, x, r) for t in {v for v in money['taxable'].values() if v not in (None, UNCLEAR)} for name, x in tx.items() if x not in (None, UNCLEAR) for r in RATES if t >= 10000 and fits(t, x, r, split[name])})
    rate = pairs[0] if len(pairs) == 1 else None
    t_proof = {'the line items add up to it': isum if isum in money['taxable'].values() else None, 'the total adds up with it': won[0] if won else None, f'the tax is exactly {rate[2]:g}% of it' if rate else '': rate[0] if rate and len({v for v in money['taxable'].values() if v not in (None, UNCLEAR)}) == 1 else None}  # a slip of a paisa or two would still fit the rate, so it cannot settle a disagreement here
    x_proof = {'the total adds up with it': won[1] if won else None, f'it is exactly {rate[2]:g}% of the taxable value' if rate else '': rate[1] if rate else None}
    out['taxable'] = settle(money['taxable'], {k: v for k, v in t_proof.items() if v is not None}, '', rupees, conf['taxable'], 'Both looks agree, but nothing else on the page proves it.', fl['taxable'], 1)
    out['tax'] = settle(tx, {k: v for k, v in x_proof.items() if v is not None}, '', rupees, min([conf[k] for k in ('cgst', 'sgst', 'igst') if any(v not in (None, UNCLEAR) for v in raw[k])] or [0.0]), 'Both looks agree, but nothing else on the page proves it.', fl['tax'], 1)
    return out


def close_up(a, first, second, key, names, f):
    v = [pick(a.get(first), *names), pick(a.get(second), *names)]
    got = [confidence(a[s], x) for s, x in zip((first, second), v) if x not in (None, UNCLEAR) and a.get(s)]
    return {n: (x if x in (None, UNCLEAR) else (f(x) if f(x) is not None else UNCLEAR)) for n, x in zip(('whole page', 'close-up'), v)}, min(got or [0.0])


def plain_money(v):
    """Receipts from other countries: 60.000 and 60,000 both mean sixty thousand, 60.50 means sixty and a half."""
    s = re.sub(r'(?i)[^0-9.,-]', '', str(v)).strip('.,')
    if not re.search(r'\d', s): return None
    m = re.fullmatch(r'(-?[\d.,]*?\d)(?:[.,](\d{2}))?', s); whole = re.sub(r'[.,]', '', m[1]) if m else ''
    return int(whole) * 100 + int(m[2] or 0) if re.fullmatch(r'-?\d+', whole) else None


def check_receipt(a, floor=None):
    """Shop receipts (CORD): total, subtotal, tax, cash and change, proved by the two sums every receipt carries."""
    fl = dict(total=.5, subtotal=.5, tax=.9, cash=.5, change=.5) | (floor or {}); N = dict(total=('total',), subtotal=('subtotal',), tax=('tax',), cash=('cash_paid', 'cash'), change=('change',), service=('service_charge',), discount=('discount',))
    v, cf = {}, {}
    for k, n in N.items(): v[k], cf[k] = close_up(a, 'full', 'bottom', k, n, plain_money)
    opt = lambda k: {0 if x is None else abs(x) for x in v[k].values() if x != UNCLEAR} or {0}; vals = lambda k: {x for x in v[k].values() if x not in (None, UNCLEAR)}
    items = parse_json((a.get('items') or {}).get('text')); items = [plain_money(i) for i in items] if isinstance(items, list) and items and all(not isinstance(i, (dict, list)) for i in items) else []; isum = sum(items) if items and None not in items else None
    up = {}
    for s in vals('subtotal') | ({isum} if isum else set()):
        for t in opt('tax'):
            for c in opt('service'):
                for d in opt('discount'): up.setdefault(s + t + c - d, (s, t))
    paid = {c - g: (c, g) for c in vals('cash') for g in opt('change')}
    first = next(iter(vals('total')), None) if len(vals('total')) == 1 else None
    pick_one = lambda pool: first if first in pool else (next(iter(pool)) if len(pool) == 1 else None)
    a1, a2 = pick_one(up), pick_one(paid) if paid else None
    a2 = a2 if a2 in vals('total') | set(up) else None; a1 = a1 if a1 in vals('total') | set(paid) else None
    out = {'total': settle(v['total'], {'the lines add up to it': a1, 'cash minus change gives it': a2}, '', rupees, cf['total'], 'Both looks agree, but nothing else on the page proves it.' if fl.get('strict') else '', fl['total'])}
    won = out['total']['value'] if out['total']['status'] == 'accept' else None
    out['subtotal'] = settle(v['subtotal'], {'the items add up to it': isum if isum in vals('subtotal') else None, 'the total adds up with it': up[won][0] if won in up and up[won][0] in vals('subtotal') else None}, '', rupees, cf['subtotal'], '', fl['subtotal'])
    out['tax'] = settle(v['tax'], {'the total adds up with it': up[won][1] if won in up and up[won][1] else None}, '', rupees, cf['tax'], '', fl['tax'])
    for k, i in (('cash', 0), ('change', 1)): out[k] = settle(v[k], {'the total adds up with it': paid[won][i] if won in paid and paid[won][i] in vals(k) else None}, '', rupees, cf[k], '', fl[k])
    return out


def check_fatura(a, floor=None):
    """Public invoice benchmark (FATURA): number, two dates, and a total that many pages also print in words."""
    fl = dict(total=.5, invoice_no=.9, date=.9, due_date=.9) | (floor or {}); v, cf = {}, {}
    for k, s, n, f in (('invoice_no', 'top', ('invoice_no', 'invoice_number'), norm_no), ('date', 'top', ('invoice_date',), to_date), ('due_date', 'top', ('due_date',), to_date), ('total', 'bottom', ('total',), plain_money)):
        v[k], cf[k] = close_up(a, 'full', s, k, n, f)
    said = (a.get('words') or {}).get('text', ''); words = words_to_paise(re.sub(r'(?i)total in words|amount in words|[:.]', ' ', said)) if said.strip().upper() not in ('', 'NONE', 'NONE.') else None
    figs = {x for x in v['total'].values() if x not in (None, UNCLEAR)}
    clash = f'The figures say {rupees(min(figs))} but the words say {rupees(words)}.' if words and len(figs) == 1 and words not in figs else ''
    return {'total': settle(v['total'], {'the amount in words matches': words}, clash, rupees, cf['total'], '', fl['total'])} | {k: settle(v[k], {}, '', str, cf[k], '', fl[k]) for k in ('invoice_no', 'date', 'due_date')}


CHECK = {'bill': check_bill, 'cord': check_receipt, 'fatura': check_fatura}
