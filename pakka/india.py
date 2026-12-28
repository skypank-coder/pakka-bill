"""Rules that Indian invoices carry inside them: amounts in words, GSTIN check letter, dates and tax sums."""
import re

ONES = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
TENS = [None, None] + 'twenty thirty forty fifty sixty seventy eighty ninety'.split()
SCALE = {'crore': 10_000_000, 'crores': 10_000_000, 'lakh': 100_000, 'lakhs': 100_000, 'lac': 100_000, 'lacs': 100_000, 'million': 1_000_000, 'thousand': 1000}
UNITS = {w: i for i, w in enumerate(ONES)} | {w: i * 10 for i, w in enumerate(TENS) if w} | {'fourty': 40, 'ninty': 90}


def _under_hundred(n):
    return ONES[n] if n < 20 else TENS[n // 10] + ('' if n % 10 == 0 else '-' + ONES[n % 10])


def number_words(n):
    """1234567 -> twelve lakh thirty-four thousand five hundred sixty-seven"""
    if n == 0:
        return 'zero'
    out = []
    for name, size in (('crore', 10_000_000), ('lakh', 100_000), ('thousand', 1000), ('hundred', 100)):
        if n >= size:
            q, n = divmod(n, size)
            out.append((number_words(q) if q > 99 else _under_hundred(q)) + ' ' + name)
    if n:
        out.append(_under_hundred(n))
    return ' '.join(out)


def amount_words(paise):
    rupees, p = divmod(paise, 100)
    return 'Rupees ' + number_words(rupees).title() + (f' and {_under_hundred(p).title()} Paise' if p else '') + ' Only'


def words_to_paise(text):
    """Reads an amount written in words. Returns None if any word is not understood, so a bad read never passes as a number."""
    t = re.sub(r'[^a-z ]', ' ', re.sub(r'-\s+', '-' , str(text or '').lower()).replace('-\n', ''))
    if m := re.fullmatch(r'(.*)\bpoint\b\s*([a-z ]+?)\s*(?:only)?\s*', t):  # "eight hundred and five point four eight"
        whole, part = words_to_paise(m[1]), [UNITS.get(w) for w in m[2].split() if w != 'and']
        if whole is None or None in part or not part:
            return None
        if len(part) == 1:
            return whole + (part[0] * 10 if part[0] < 10 else part[0])
        return whole + (part[0] * 10 + part[1] if part[0] < 10 else part[0] + part[1]) if len(part) == 2 and part[1] < 10 else None
    words = [w for w in t.split() if w not in ('rupees', 'rupee', 'rs', 'inr', 'indian', 'only', 'and', 'in', 'words', 'amount', 'total', 'the', 'a')]
    if not words:
        return None
    if 'paise' in words or 'paisa' in words:
        # the paise are whatever follows the last "and" or "rupees"; without either the split is a guess, so give up
        before = re.split(r'\bpais[ea]\b', t)[0]
        cut = max(before.rfind(' and '), before.rfind(' rupees ', 8), before.rfind(' only '))
        if cut < 0:
            return None
        whole, part = words_to_paise(before[:cut]), words_to_paise(before[cut:])
        return None if whole is None or part is None or part >= 10_000 else whole + part // 100
    total = group = 0
    for w in words:
        if w in UNITS:
            group += UNITS[w]
        elif w == 'hundred':
            group = max(group, 1) * 100
        elif w in SCALE:
            total += max(group, 1) * SCALE[w]
            group = 0
        else:
            return None
    return (total + group) * 100


def to_paise(value):
    """'Rs. 1,23,456.50' -> 12345650. Returns None when the text is not one clear amount."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return round(value * 100)
    s = re.sub(r'(?i)(rs\.?|inr|₹|rupees|/-|[\s])', '', str(value)).replace(',', '').strip('.=:')
    m = re.fullmatch(r'\(?([+-]?\d+)(?:\.(\d{1,2}))?0*\)?', s)
    return None if not m else (abs(int(m[1])) * 100 + int((m[2] or '0').ljust(2, '0'))) * (-1 if m[1].startswith('-') else 1)


CODE = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
STATES = {'01': 'Jammu and Kashmir', '02': 'Himachal Pradesh', '03': 'Punjab', '06': 'Haryana', '07': 'Delhi', '08': 'Rajasthan', '09': 'Uttar Pradesh', '10': 'Bihar',
          '18': 'Assam', '19': 'West Bengal', '20': 'Jharkhand', '21': 'Odisha', '22': 'Chhattisgarh', '23': 'Madhya Pradesh', '24': 'Gujarat', '27': 'Maharashtra',
          '29': 'Karnataka', '30': 'Goa', '32': 'Kerala', '33': 'Tamil Nadu', '36': 'Telangana', '37': 'Andhra Pradesh'}


def gstin_letter(first14):
    total = 0
    for i, ch in enumerate(first14):
        v = CODE.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return CODE[(36 - total % 36) % 36]


def clean_gstin(value):
    return re.sub(r'[^0-9A-Z]', '', str(value or '').upper())


def gstin_ok(value):
    """A GSTIN carries its own check letter, so most single misreads can be caught without any other copy."""
    g = clean_gstin(value)
    return bool(re.fullmatch(r'\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]', g)) and gstin_letter(g[:14]) == g[14]


TO_LETTER, TO_DIGIT = str.maketrans('01582', 'OISBZ'), str.maketrans('OQDILSBZ', '00011582')


def gstin_repair(value):
    """Zero and the letter O look alike, but the format of a GSTIN says which places hold letters and which hold digits.
    A repaired number is only used when its check letter then comes out right. Otherwise the reading is returned as it was."""
    g = clean_gstin(value)
    if len(g) != 15 or gstin_ok(g): return g
    fixed = g[:2].translate(TO_DIGIT) + g[2:7].translate(TO_LETTER) + g[7:11].translate(TO_DIGIT) + g[11].translate(TO_LETTER) + g[12] + g[13].translate(TO_LETTER)
    for last in {g[14], {'0': 'O', 'O': '0', '1': 'I', 'I': '1'}.get(g[14], g[14])}:
        if gstin_ok(fixed + last): return fixed + last
    return g


MONTH = {m: i + 1 for i, m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split())}


def to_date(value):
    """Indian day-first dates -> YYYY-MM-DD, or None."""
    s = str(value or '').strip().lower()
    if m := re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})', s):
        y, mo, d = map(int, m.groups())
    elif m := re.fullmatch(r'(\d{1,2})[\s./-]+(\d{1,2})[\s./-]+(\d{4}|\d{2})', s):
        d, mo, y = map(int, m.groups())
    elif m := re.fullmatch(r'(\d{1,2})(?:st|nd|rd|th)?[\s./,-]*([a-z]{3})[a-z]*[\s./,-]*(\d{4}|\d{2})', s):
        d, mo, y = int(m[1]), MONTH.get(m[2], 0), int(m[3])
    else:
        return None
    y += 2000 if y < 100 else 0
    return f'{y:04d}-{mo:02d}-{d:02d}' if 1 <= mo <= 12 and 1 <= d <= 31 else None
