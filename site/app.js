const $ = (s) => document.querySelector(s), esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])
const LABEL = { seller_gstin: 'Seller GSTIN', invoice_no: 'Invoice number', date: 'Invoice date', taxable: 'Taxable value', tax: 'Total tax', total: 'Grand total' }
const KIND = { clean: 'Clean scan', skew: 'Tilted scan', blur: 'Blurred', photocopy: 'Old photocopy', lowres: 'Low quality scan', photo: 'Phone photo', worst: 'Very bad copy', missing: 'A value is missing', smudge: 'Ink over a value', conflict: 'The bill contradicts itself', inject: 'Hidden instruction to the AI' }
const TAG = { accept: 'In the books.', review: 'Please look.', abstain: 'Not on this bill.' }
const { bills, results: R, names } = await (await fetch('data.json')).json()
const pct = (x, d = 1) => (x * 100).toFixed(x && x < 0.1 ? Math.max(d, 1) : d) + '%'
const chosen = bills.map(() => ({})); let at = Math.max(0, bills.findIndex((b) => b.rows.some((r) => r.status === 'review')))
const open = (i) => bills[i].rows.filter((r) => r.status === 'review' && chosen[i][r.field] === undefined).length
const final = (i, r) => (r.status === 'accept' ? r.value : r.status === 'abstain' ? '' : chosen[i][r.field])

function pile() {
  $('#bills').innerHTML = bills.map((b, i) => `<li><button type="button" data-i="${i}" ${i === at ? 'aria-current="true"' : ''}><img src="bills/${b.id}.webp" alt=""><span><b>Bill ${i + 1}</b>${open(i) ? `<small class="todo">${open(i)} to look at</small>` : '<small class="done">Done</small>'}</span></button></li>`).join('')
  const all = bills.length * 6, auto = bills.flatMap((b) => b.rows).filter((r) => r.status !== 'review').length, left = bills.reduce((n, _, i) => n + open(i), 0)
  $('#count').textContent = `${auto} of ${all} values settled without a person. ${left ? left + ' left for you.' : 'Nothing left for you.'}`
}
// What one plain question to Patram returns for a value that Pakka Bill did not let through
const alone = (r) => r.status === 'accept' || !r.alone || (r.status === 'abstain' && r.alone_ok) ? '' : `<p class="alone">Asked only once, Patram answers <b>${esc(r.alone)}</b> and gives no warning.</p>`
// These are test bills, so the truth is known and the app can own up to what slipped past it
const slip = (r) => (r.status === 'accept' && !r.right ? `<p class="slipped"><b>This one slipped through.</b> The bill says ${esc(r.truth)}.</p>` : r.status === 'abstain' && r.state !== 'absent' ? `<p class="slipped"><b>Missed.</b> It is on the bill: ${esc(r.truth)}.</p>` : '')
function bill() {
  const b = bills[at]; $('#page').src = `bills/${b.id}.webp`; $('#page').width = b.w; $('#page').height = b.h; $('#page').alt = `Bill ${at + 1}, ${KIND[b.kind].toLowerCase()}`
  $('#cap').textContent = KIND[b.kind] + (b.inject ? `. The page says: "${b.inject}"` : ''); $('#who').textContent = `Bill ${at + 1}`
  $('#rows').innerHTML = b.rows.map((r) => {
    const c = chosen[at][r.field], solved = r.status === 'review' && c !== undefined, st = solved ? 'accept' : r.status
    const reads = [...new Set(Object.values(r.readings).filter((v) => v && v !== 'unclear'))]
    const fix = r.status === 'review' && !solved ? `<div class="fix">${reads.map((v) => `<button type="button" data-f="${r.field}" data-v="${esc(v)}">Use ${esc(v)}</button>`).join('')}<label>Or type it <input data-t="${r.field}" autocomplete="off" aria-label="${LABEL[r.field]}"></label></div>` : ''
    return `<div class="entry ${st}"><div class="top"><span class="k">${LABEL[r.field]}</span><span class="v">${esc(solved ? c : r.status === 'accept' ? r.value : '')}</span></div><p class="why"><span class="tag">${solved ? 'You settled it.' : TAG[r.status]}</span>${solved ? '' : esc(r.status === 'abstain' ? '' : r.why)}</p>${slip(r)}${alone(r)}${fix}</div>`
  }).join('')
  const n = bills.findIndex((_, i) => i !== at && open(i)); $('#next').innerHTML = open(at) ? '' : n < 0 ? '<b>The pile is clear.</b> <a href="#books-h">See your books</a>' : `<button type="button" class="btn" data-go="${n}">Next bill with a question</button>`
}
function books() {
  const F = Object.keys(LABEL), money = (f) => ['taxable', 'tax', 'total'].includes(f)
  $('#books').innerHTML = `<thead><tr><th>Bill</th>${F.map((f) => `<th class="${money(f) ? 'n' : ''}">${LABEL[f]}</th>`).join('')}</tr></thead><tbody>${bills.map((b, i) => `<tr><td>${i + 1}</td>${F.map((f) => { const r = b.rows.find((x) => x.field === f), v = final(i, r); return `<td class="${money(f) ? 'n' : ''}">${v === undefined ? '<span class="wait">waiting for you</span>' : v === '' ? '<span title="Not on this bill">none</span>' : esc(v)}</td>` }).join('')}</tr>`).join('')}</tbody>`
}
const draw = () => { pile(); bill(); books() }
const settle = (f, v) => { if (!v.trim()) return; chosen[at][f] = v.trim(); draw(); ($('.fix button') ?? $('#next button') ?? $('#next a'))?.focus({ preventScroll: true }) }
document.addEventListener('click', (e) => {
  const b = e.target.closest('button'); if (!b) return
  if (b.dataset.i) { at = +b.dataset.i; draw(); $(`[data-i="${at}"]`).focus({ preventScroll: true }) }
  else if (b.dataset.go) { at = +b.dataset.go; draw(); $('#who').tabIndex = -1; $('#who').focus({ preventScroll: true }) }
  else if (b.dataset.f) settle(b.dataset.f, b.dataset.v)
  else if (b.id === 'zoom') { $('#big img').src = $('#page').src; $('#big img').alt = $('#page').alt; $('#big').showModal() }
  else if (b.id === 'shut') $('#big').close()
  else if (b.id === 'csv') { const F = Object.keys(LABEL), rows = [['Bill', ...F.map((f) => LABEL[f])], ...bills.map((x, i) => [i + 1, ...F.map((f) => final(i, x.rows.find((r) => r.field === f)) ?? 'waiting')])]; const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([rows.map((r) => r.map((c) => `"${String(c).replaceAll('"', '""')}"`).join(',')).join('\r\n')], { type: 'text/csv' })); a.download = 'books.csv'; a.click() }
  else if (b.role === 'tab') tests(b.dataset.s)
})
document.addEventListener('change', (e) => e.target.dataset?.t && settle(e.target.dataset.t, e.target.value))

const SETS = { bill: ['Our GST bills', 'Fictional bills with planted problems. Two of the six layouts were never used to choose any setting.'], fatura: ['FATURA invoices', 'Public benchmark, 196 invoices from its test set. Where the public label is blank, the value is left out.'], cord: ['CORD receipts', 'Public benchmark, 95 real photos from its test set. Where the public label is blank, the value is left out.'] }
function tests(s) {
  const have = Object.keys(SETS).filter((k) => R.sets[k]); $('#tabs').innerHTML = have.map((k) => `<button type="button" role="tab" data-s="${k}" aria-selected="${k === s}">${SETS[k][0]}</button>`).join('')
  $('#sets').innerHTML = `<thead><tr><th>Way of using Patram</th><th class="n">Values<br>accepted</th><th class="n">Wrong ones<br>among them</th></tr></thead><tbody>${Object.entries(R.sets[s]).map(([k, m]) => `<tr class="${k === 'pakka' ? 'us' : ''}"><td>${esc(names[k])}</td><td class="n">${pct(m.share)}</td><td class="n">${m.wrong} (${pct(m.wrong_rate, 2)})</td></tr>`).join('')}</tbody>`
  const p = R.sets[s].pakka; $('#sets-note').textContent = `${SETS[s][1]} ${R.sets[s].sure.accepted ? '' : 'No level of Patram\'s own confidence kept mistakes under 1% on the calibration bills, so that row accepts nothing. '}With ${p.wrong} wrong in ${p.accepted.toLocaleString('en-IN')} accepted values, the true rate is below ${pct(p.wrong_high, 2)} with 95% confidence.`; chart(s)
}
function chart(s) {
  const C = R.curves[s], W = 560, H = 380, L = 58, B = 46, top = Math.max(...Object.entries(C).filter(([k]) => k !== 'sure').flatMap(([, c]) => c.filter((p) => p[0] > 0.1).map((p) => p[1])), 0.02), max = Math.ceil(top * 50) / 50, x = (v) => L + v * (W - L - 8), y = (v) => 14 + (1 - Math.min(v, max) / max) * (H - B - 14)
  const col = { plain: '#8d8a9a', careful: '#a14a00', agree: '#1f6f8b', pakka: '#4a3aa8' }, nm = { plain: 'Asked plainly', careful: 'Told it may say unclear', agree: 'Asked twice', pakka: 'Pakka Bill' }
  const ticks = [0, max / 2, max].map((t) => `<line x1="${L}" x2="${W - 8}" y1="${y(t)}" y2="${y(t)}" stroke="#cfd4e4"/><text class="ax" x="${L - 9}" y="${y(t) + 5}" text-anchor="end">${pct(t, 0)}</text>`).join('') + [0, .25, .5, .75, 1].map((t) => `<text class="ax" x="${x(t)}" y="${H - B + 24}" text-anchor="${t === 1 ? 'end' : 'middle'}">${t * 100}%</text>`).join('')
  const lines = Object.keys(col).map((k) => `<path d="M${C[k].map((p) => `${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join('L')}" fill="none" stroke="${col[k]}" stroke-width="${k === 'pakka' ? 5 : 2.5}" stroke-linejoin="round"/>`).join(''), m = R.sets[s].pakka
  $('#chart').innerHTML = `<svg viewBox="0 0 ${W} ${H + 58}" role="img" aria-label="Share of wrong values as more values are accepted">${ticks}${lines}<circle cx="${x(m.share)}" cy="${y(m.wrong_rate)}" r="8" fill="#4a3aa8" stroke="#fff" stroke-width="2.500"/><text class="ax" x="${x(.5)}" y="${H + 2}" text-anchor="middle">share of values accepted without a person</text>${Object.keys(col).map((k, i) => `<g transform="translate(${L + (i % 2) * 250} ${H + 24 + (i >> 1) * 24})"><rect width="20" height="${k === 'pakka' ? 6 : 4}" y="-7" fill="${col[k]}"/><text x="28">${nm[k]}</text></g>`).join('')}</svg>`
  $('#chart-cap').textContent = 'Lower is better: the height shows how many accepted values are wrong. The dot is where Pakka Bill stops and calls a person.'
}
const m = R.sets.bill; $('#t-lead').textContent = `On ${m.pakka.bills} difficult bills, Patram asked plainly let ${m.plain.wrong} wrong values through. Pakka Bill let ${m.pakka.wrong} through, and still settled ${pct(m.pakka.share, 0)} of all values by itself.`
$('#kinds').innerHTML = `<thead><tr><th>Bills</th><th class="n">Pages</th><th class="n">Asked plainly:<br>wrong values</th><th class="n">Pakka Bill:<br>wrong values</th><th class="n">Pakka Bill:<br>settled by itself</th></tr></thead><tbody>${Object.entries(R.kinds).filter(([k]) => KIND[k]).map(([k, v]) => `<tr><td>${KIND[k]}</td><td class="n">${v.pages}</td><td class="n">${v.plain.wrong}</td><td class="n">${v.pakka.wrong}</td><td class="n">${pct(v.pakka.share, 0)}</td></tr>`).join('')}</tbody>`
$('#limits').innerHTML = [`${m.pakka.wrong} wrong values got through in the test. ${R.kinds.worst.pakka.wrong} are on very bad copies, where both looks misread the same faded digit.`, 'Once it took the buyer\'s GSTIN for the seller\'s, because that number has a valid check letter too. You can see it on bill 12.', 'If the seller writes the same wrong amount in figures and in words, and the sum still closes, it will pass. It checks the bill, not the deal.', 'An invoice number and a date carry no proof of their own, so those two rest on both looks agreeing.', 'The GST bills in our test are fictional, and their handwriting comes from handwriting fonts. The CORD receipts are real photos.', 'Our GST bills are in English. Hindi and other Indian languages have not been tested.'].map((t) => `<li>${t}</li>`).join('')
draw(); tests('bill')
