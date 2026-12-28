import random
from pakka.india import *


def test_words_round_trip():
    r = random.Random(1)
    for n in [0, 100, 1900, 2000, 9999, 10_000, 10_100, 100_000_00, 1_00_00_000_00, 12_34_567_89] + [r.randrange(1, 5_00_00_000_00) for _ in range(20000)]:
        assert words_to_paise(amount_words(n)) == n, (n, amount_words(n))


def test_words_reject_what_they_do_not_know():
    for t in ('', None, 'Rupees Fivve Hundred Only', 'one hundred twenty x', 'N/A'):
        assert words_to_paise(t) is None


def test_amounts():
    assert to_paise('Rs. 1,23,456.50') == 12345650 and to_paise('₹ 500/-') == 50000 and to_paise('1,000') == 100000 and to_paise(12.5) == 1250
    assert to_paise('12 or 13') is None and to_paise('unclear') is None and to_paise(None) is None and to_paise('1.234.5') is None


def test_gstin():
    assert gstin_ok('27AAPFU0939F1ZV') and not gstin_ok('27AAPFU0939F1ZW') and not gstin_ok('27AAPFU0938F1ZV')
    base, missed, n = '27AAPFU0939F1ZV', 0, 0
    for i in range(15):
        for c in CODE:
            if c != base[i]:
                n += 1; missed += gstin_ok(base[:i] + c + base[i + 1:])
    assert missed == 0, (missed, n)


def test_dates():
    assert to_date('05/04/2026') == '2026-04-05' and to_date('5-Apr-26') == '2026-04-05' and to_date('5th April 2026') == '2026-04-05' and to_date('2026-04-05') == '2026-04-05' and to_date('45/04/2026') is None


def test_words_with_point():
    assert words_to_paise('eight hundred and thirty-eight point four eight') == 83848 and words_to_paise('five point zero nine') == 509 and words_to_paise('five hundred and seven point two') == 50720 and words_to_paise('one point forty-two') == 142
