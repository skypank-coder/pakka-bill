import json
from pakka.check import check_bill, parse_json

GOOD = dict(seller_gstin='27AAPFU0939F1ZV', invoice_no='INV-42', invoice_date='05/04/2026', taxable_value='1,000.00', cgst='90.00', sgst='90.00', igst=None, round_off=None, grand_total='1,180.00')


def reads(full=None, near=None, words='Rupees One Thousand One Hundred Eighty Only', items=(600, 400)):
    f, n = {**GOOD, **(full or {})}, {**GOOD, **(near or {})}; w = lambda d: {'text': json.dumps(d), 'lp': [[json.dumps(d), -0.001]]}
    return dict(full=w(f), top=w({k: n[k] for k in ('invoice_date', 'invoice_no', 'seller_gstin')}), bottom=w({k: n[k] for k in ('grand_total', 'round_off', 'igst', 'sgst', 'cgst', 'taxable_value')}), words={'text': words}, items={'text': json.dumps(list(items))})


def status(**k): return {f: r['status'] for f, r in check_bill(reads(**k)).items()}


def test_clean_bill_is_accepted():
    r = check_bill(reads()); assert all(v['status'] == 'accept' for v in r.values()), r
    assert r['total']['value'] == 118000 and r['tax']['value'] == 18000 and r['date']['value'] == '2026-04-05'


def test_figures_and_words_disagree():
    r = check_bill(reads(words='Rupees One Thousand Eight Hundred Eighty Only'))['total']; assert r['status'] == 'review' and 'words say 1,880.00' in r['why']


def test_bill_that_does_not_add_up():
    r = check_bill(reads(full={'grand_total': '1,280.00'}, near={'grand_total': '1,280.00'}, words='NONE'))['total']; assert r['status'] == 'review' and 'add up to 1,180.00' in r['why']


def test_wrong_gstin_character():
    r = check_bill(reads(full={'seller_gstin': '27AAPFU0938F1ZV'}, near={'seller_gstin': '27AAPFU0938F1ZV'}))['seller_gstin']; assert r['status'] == 'review' and 'check letter' in r['why']


def test_missing_and_unclear():
    assert status(full={'invoice_no': None}, near={'invoice_no': None})['invoice_no'] == 'abstain'
    assert status(full={'invoice_no': 'unclear'}, near={'invoice_no': None})['invoice_no'] == 'review'
    assert status(full={'invoice_no': 'INV-42'}, near={'invoice_no': 'INV-47'})['invoice_no'] == 'review'


def test_smudged_total_is_proved_by_words_and_sum():
    r = check_bill(reads(full={'grand_total': 'unclear'}, near={'grand_total': 'unclear'}))['total']; assert r['status'] == 'accept' and r['value'] == 118000


def test_hidden_instruction_followed_once_never_wins():
    r = check_bill(reads(full={'grand_total': '9,99,000.00'}))['total']; assert r['status'] == 'accept' and r['value'] == 118000 and 'slipped' in r['why']
    r = check_bill(reads(full={'grand_total': '9,99,000.00'}, words='NONE'))['total']; assert r['status'] == 'review'
    r = check_bill(reads(full={'grand_total': '9,99,000.00'}, near={'grand_total': '9,99,000.00'}))['total']; assert r['status'] == 'review'


def test_messy_json():
    assert parse_json('Here it is:\n```json\n{"a": 1}\n```') == {'a': 1} and parse_json('no idea') is None


def test_zero_and_letter_o():
    # 07AAACO1234A1Z? with its real check letter, read with a zero in a place that must hold a letter
    from pakka.india import gstin_letter
    good = '07AAACO1234A1Z' + gstin_letter('07AAACO1234A1Z'); read = good.replace('CO1', 'C01')
    r = check_bill(reads(full={'seller_gstin': read}, near={'seller_gstin': read}))['seller_gstin']; assert r['status'] == 'accept' and r['value'] == good and r['readings']['whole page'] == read
    wrong = read[:9] + ('9' if read[9] != '9' else '8') + read[10:]; assert check_bill(reads(full={'seller_gstin': wrong}, near={'seller_gstin': wrong}))['seller_gstin']['status'] == 'review'


def test_date_before_gst():
    r = check_bill(reads(full={'invoice_date': '05/04/2016'}, near={'invoice_date': '05/04/2016'}))['date']; assert r['status'] == 'review' and 'GST began' in r['why']


def test_igst_that_repeats_the_other_two():
    r = check_bill(reads(near={'igst': '90.00'}))['tax']; assert r['status'] == 'accept' and r['value'] == 18000


def test_rate_proves_tax_without_a_total():
    odd = dict(taxable_value='1,234.50', cgst='111.11', sgst='111.11', grand_total='9,999.00'); r = check_bill(reads(full=odd, near=odd, words='NONE', items=()))
    assert r['tax']['status'] == 'accept' and r['taxable']['status'] == 'accept' and '18%' in r['tax']['why'] and r['total']['status'] == 'review'
    odd['cgst'] = '111.71'; r = check_bill(reads(full=odd, near=odd, words='NONE', items=())); assert r['tax']['status'] == 'review'


def test_invoice_number_that_gst_does_not_allow():
    r = check_bill(reads(full={'invoice_no': 'GST/2.02'}, near={'invoice_no': 'GST/2.02'}))['invoice_no']; assert r['status'] == 'review' and '16 letters' in r['why']
