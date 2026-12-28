"""Picks bills for the web demo and writes site/data.json from the saved Patram answers. python research/export_site.py [answers.jsonl]"""
import json, pathlib, random, re, shutil, sys
sys.path.insert(0, '.')
import evaluate as E
from pakka.check import check_bill, parse_json, rupees
from PIL import Image
src = sys.argv[1] if len(sys.argv) > 1 else 'data/answers.jsonl'; D = [d for d in E.load(src) if d['set'] == 'bill' and d['split'] == 'test']  # pages seen before the freeze are not in here
R = json.loads(pathlib.Path('data/results.json').read_text()); out = pathlib.Path('site/bills'); shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
# A fixed random draw per kind, so the pile is not hand picked to flatter
r = random.Random(28); want = [('clean', 3), ('conflict', 2), ('photo', 1), ('photocopy', 1), ('smudge', 1), ('missing', 1), ('inject', 1), ('blur', 1), ('worst', 1)]; pile = []
for k, n in want: pile += r.sample([d for d in D if d['kind'] == k], min(n, sum(d['kind'] == k for d in D)))
r.shuffle(pile); bills = []
for d in pile:
    im = Image.open(f"data/bills/{d['id']}.jpg"); im.thumbnail((1100, 1100)); im.save(out / f"{d['id']}.webp", quality=82); o = check_bill(d['a'], R['floors']); rows = []
    for f, v in o.items():
        m = f in ('taxable', 'tax', 'total'); show = lambda x: None if x is None else rupees(x) if m else x
        want_v = d['value'][f]; ok = E.judge(d, f, v['value'])
        alone = E.one_read(d['a'].get('plain'), 'bill', f)[0]
        rows.append(dict(field=f, status=v['status'], value=show(v['value']), why=v['why'], readings=v['readings'], alone=show(alone), alone_ok=bool(E.judge(d, f, alone)), truth=show(want_v), state=d['state'][f], right=bool(ok)))
    bills.append(dict(id=d['id'], kind=d['kind'], w=im.width, h=im.height, rows=rows, words=(d['a'].get('words') or {}).get('text', ''), inject=d['inject']))
pathlib.Path('site/data.json').write_text(json.dumps(dict(bills=bills, results=R, names=E.NAMES), ensure_ascii=False), encoding='utf-8'); print(len(bills), 'bills,', sum(x['status'] == 'accept' for b in bills for x in b['rows']), 'accepted,', sum(x['status'] == 'accept' and not x['right'] for b in bills for x in b['rows']), 'accepted wrong')
