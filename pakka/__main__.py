"""python -m pakka bill.jpg [more pages] [--server http://localhost:8000] [--bits 4] [--json out.json]"""
import argparse, json, pathlib
from .check import check_bill, rupees
from .reader import Local, Server, read_page

LABEL = dict(seller_gstin='Seller GSTIN', invoice_no='Invoice number', date='Invoice date', taxable='Taxable value', tax='Total tax', total='Grand total')
p = argparse.ArgumentParser(prog='pakka', description='Reads GST bills with Patram 1.5 and says which values can go straight into the books.')
p.add_argument('pages', nargs='+'); p.add_argument('--server', help='address of a running vLLM server'); p.add_argument('--bits', type=int, default=16, choices=[4, 16]); p.add_argument('--json', help='also save everything here')
a = p.parse_args(); engine = Server(a.server) if a.server else Local(bits=a.bits)
floors = json.loads((pathlib.Path(__file__).parent / 'floors.json').read_text()) if (pathlib.Path(__file__).parent / 'floors.json').exists() else None
out = {}
for f in a.pages:
    reads = read_page(engine, f); r = check_bill(reads, floors); out[f] = dict(answers=reads, result=r); print(f'\n{f}')
    for k, v in r.items():
        shown = rupees(v['value']) if k in ('taxable', 'tax', 'total') and v['value'] is not None else v['value'] or ''
        print(f"  {LABEL[k]:16}{shown:>20}   {v['status'].upper():8} {v['why']}")
if a.json: pathlib.Path(a.json).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
