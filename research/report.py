"""Fills the README tables, the chart and the two-page write-up from data/results.json, so no number is typed by hand.

python research/report.py            needs Chrome for the PDF
"""
import html, json, pathlib, re, subprocess, sys

R = json.loads(pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else 'data/results.json').read_text()); OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else '.')
NAMES = dict(plain='Patram, asked plainly', careful='Patram, told it may say unclear', sure='Patram, only when its own confidence is high', agree='Patram asked twice, both must match', pakka='Pakka Bill')
SETS = dict(bill='Our GST bills, built to be difficult', fatura='FATURA invoices, public', cord='CORD receipts, public, real photos')
KIND = dict(clean='Clean scan', skew='Tilted scan', blur='Blurred', photocopy='Old photocopy', lowres='Low quality scan', photo='Phone photo', worst='Very bad copy', missing='A value is missing', smudge='Ink over a value', conflict='The bill contradicts itself', inject='Hidden instruction to the AI')
pct = lambda x, d=1: f'{x * 100:.{d}f}%'; num = lambda n: f'{n:,}'


def chart(s='bill'):
    C = R['curves'][s]; W, H, L, B = 560, 330, 54, 44; col = dict(plain='#8d8a9a', careful='#a14a00', agree='#1f6f8b', pakka='#4a3aa8')
    top = max([p[1] for k in col for p in C[k] if p[0] > .1] + [.02]); top = -(-top * 50 // 1) / 50; x = lambda v: L + v * (W - L - 10); y = lambda v: 12 + (1 - min(v, top) / top) * (H - B - 12); g = []
    for t in (0, top / 2, top): g.append(f'<line x1="{L}" x2="{W - 10}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="#cfd4e4"/><text x="{L - 8}" y="{y(t) + 5:.1f}" text-anchor="end">{pct(t, 0 if (t * 100).is_integer() else 1)}</text>')
    for t in (0, .25, .5, .75, 1): g.append(f'<text x="{x(t):.1f}" y="{H - B + 22}" text-anchor="{"end" if t == 1 else "middle"}">{t * 100:.0f}%</text>')
    for k, c in col.items(): g.append(f'<path d="M{"L".join(f"{x(a):.1f} {y(b):.1f}" for a, b in C[k])}" fill="none" stroke="{c}" stroke-width="{4.5 if k == "pakka" else 2.2}" stroke-linejoin="round"/>')
    m = R['sets'][s]['pakka']; g.append(f'<circle cx="{x(m["share"]):.1f}" cy="{y(m["wrong_rate"]):.1f}" r="7" fill="#4a3aa8" stroke="#fff" stroke-width="2.500"/><text x="{x(.5):.1f}" y="{H + 2}" text-anchor="middle">share of values accepted without a person</text>'.replace('2.500', '2.5'))
    for i, (k, c) in enumerate(col.items()): g.append(f'<g transform="translate({L + i % 2 * 252} {H + 26 + i // 2 * 22})"><rect width="20" height="{5 if k == "pakka" else 3}" y="-6" fill="{c}"/><text x="28">{NAMES[k]}</text></g>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H + 56}" font-family="Mukta, Segoe UI, Arial, sans-serif" font-size="14" fill="#1c1a26" role="img" aria-label="Share of wrong values among those accepted, as more are accepted. Lower is better."><rect width="100%" height="100%" fill="#fff"/>{"".join(g)}</svg>'


def table_md(s):
    rows = [f'| {"**" if k == "pakka" else ""}{NAMES[k]}{"**" if k == "pakka" else ""} | {pct(m["share"])} | {m["wrong"]} of {num(m["accepted"])} | {pct(m["wrong_rate"], 2)} | {m["bills_with_wrong"]} of {m["bills"]} |' for k, m in R['sets'][s].items()]
    return f'**{SETS[s]}** ({R["sets"][s]["pakka"]["bills"]} pages)\n\n| Way of using Patram 1.5 | Accepted without a person | Wrong among them | Wrong rate | Pages with a wrong value |\n|:--|--:|--:|--:|--:|\n' + '\n'.join(rows)


def kinds_md():
    return '| Kind of bill | Pages | Asked plainly: wrong values | Pakka Bill: wrong values | Pakka Bill: settled by itself |\n|:--|--:|--:|--:|--:|\n' + '\n'.join(f'| {KIND[k]} | {v["pages"]} | {v["plain"]["wrong"]} | {v["pakka"]["wrong"]} | {pct(v["pakka"]["share"], 0)} |' for k, v in R['kinds'].items() if k in KIND)


def fill(text, parts):
    for k, v in parts.items(): text = re.sub(rf'(<!-- {k} -->\n).*?(\n<!-- /{k} -->)', lambda m: m[1] + v + m[2], text, flags=re.S)
    return text


def table_html(s):
    return '<table><tr><th>' + SETS[s] + f', {R["sets"][s]["pakka"]["bills"]} pages</th><th>Accepted</th><th>Wrong among them</th></tr>' + ''.join(f'<tr class="{k}"><td>{NAMES[k]}</td><td>{pct(m["share"])}</td><td>{m["wrong"]} of {num(m["accepted"])} ({pct(m["wrong_rate"], 2)})</td></tr>' for k, m in R['sets'][s].items()) + '</table>'


def main():
    (OUT / 'docs').mkdir(parents=True, exist_ok=True); (OUT / 'docs/chart.svg').write_text(chart(), encoding='utf-8')
    if (OUT / 'README.md').exists():
        p = OUT / 'README.md'; p.write_text(fill(p.read_text(encoding='utf-8'), {'results': '\n\n'.join(table_md(s) for s in SETS if s in R['sets']), 'kinds': kinds_md()}), encoding='utf-8', newline='\n')
    t = pathlib.Path('docs/writeup.src.html').read_text(encoding='utf-8'); b = R['sets']['bill']
    words = {'chart': chart(), **{f'table_{s}': table_html(s) for s in R['sets']}, 'plain_wrong': b['plain']['wrong'], 'pakka_wrong': b['pakka']['wrong'], 'pakka_accepted': num(b['pakka']['accepted']), 'pakka_share': pct(b['pakka']['share'], 0), 'pakka_limit': pct(b['pakka']['wrong_high'], 2), 'bills': b['pakka']['bills'], 'absent': b['pakka']['absent'], 'plain_rate': pct(b['plain']['wrong_rate'], 1), 'pakka_rate': pct(b['pakka']['wrong_rate'], 2)}
    t = re.sub(r'\{\{(\w+)\}\}', lambda m: str(words[m[1]]), t); page = OUT / 'docs/_writeup.html'; page.write_text(t, encoding='utf-8')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        c = p.chromium.launch(channel='chrome'); g = c.new_page(); g.goto(page.resolve().as_uri()); g.wait_for_timeout(500); g.pdf(path=str(OUT / 'docs/writeup.pdf'), format='A4', print_background=True, prefer_css_page_size=True); c.close()
    page.unlink(); print('README tables, docs/chart.svg and docs/writeup.pdf are up to date')


if __name__ == '__main__': main()
