<p align="center"><a href="https://skypank-coder.github.io/pakka-bill/"><img src="site/card.png" alt="Pakka Bill. Indian bills write the total twice. Patram 1.5 reads both, and the bill's own proofs decide what is safe to accept." width="820"></a></p>

<p align="center"><a href="https://skypank-coder.github.io/pakka-bill/">Open the demo</a> &nbsp;·&nbsp; <a href="https://youtu.be/9JcSVaQjwsE">Watch the video</a> &nbsp;·&nbsp; <a href="docs/writeup.pdf">Read the 2-page write-up</a> &nbsp;·&nbsp; <a href="https://colab.research.google.com/github/skypank-coder/pakka-bill/blob/main/notebooks/try_pakka.ipynb">Try your own bill on Colab</a></p>

Entry for the Patram Innovision Hackathon by BharatGen, **Track 3: Zero silent errors**.

## The problem

A small business types its purchase bills into its books so that it can claim GST credit. When software reads the bills, a wrong digit looks exactly like a right one, and nobody notices until the tax return does not match.

Pakka Bill reads each bill with Patram 1.5 and gives one of three answers for every value:

| Answer | Meaning |
|:--|:--|
| **Accept** | The value is proven by the bill itself. It can go into the books. |
| **Send for review** | A person should look, and the reason is given in plain words. |
| **Abstain** | The value is not on this bill. |

## How it works

An Indian GST bill carries its own proofs. The total is written in figures and again in words. Taxable value, tax and round off must add up to the total. The last character of a GSTIN is worked out from the other fourteen, and its format says which places hold a letter and which hold a digit.

1. **Patram does all the reading.** It reads the whole page, then a close-up of the same part with the questions in another order. It copies the amount in words and the line item amounts. That is five questions a page, and it may answer "unclear" to any of them.
2. **The proofs decide.** A total is accepted when both looks agree and the words or the sum confirm it. Tax is also proven when it is exactly one of the fixed GST rates of the taxable value. If the words and the figures on the page disagree, the bill goes to a person, however sure the model is.
3. **Values without a proof get a stricter rule.** An invoice number or a date is accepted only when both looks agree and the model's own token probability is above a limit. That limit was chosen on separate calibration bills. An invoice number must also follow rule 46 of the CGST Rules, and a date cannot be older than GST itself.

There is no second model and no fine-tuning. The rules are in [`pakka/check.py`](pakka/check.py) and the questions are in [`pakka/prompts.py`](pakka/prompts.py).

## Results

A value counts as wrong when it was accepted and does not match the truth, when it was accepted although it is not on the page, or when it was accepted although the bill contradicts itself.

<!-- results -->
**Our GST bills, built to be difficult** (265 pages)

| Way of using Patram 1.5 | Accepted without a person | Wrong among them | Wrong rate | Pages with a wrong value |
|:--|--:|--:|--:|--:|
| Patram, asked plainly | 97.0% | 215 of 1,542 | 13.94% | 135 of 265 |
| Patram, told it may say unclear | 97.0% | 184 of 1,543 | 11.92% | 108 of 265 |
| Patram, only when its own confidence is high | 0.0% | 0 of 0 | 0.00% | 0 of 265 |
| Patram asked twice, both must match | 82.8% | 83 of 1,317 | 6.30% | 68 of 265 |
| **Pakka Bill** | 86.9% | 8 of 1,381 | 0.58% | 6 of 265 |

**FATURA invoices, public** (196 pages)

| Way of using Patram 1.5 | Accepted without a person | Wrong among them | Wrong rate | Pages with a wrong value |
|:--|--:|--:|--:|--:|
| Patram, asked plainly | 99.8% | 2 of 657 | 0.30% | 2 of 196 |
| Patram, told it may say unclear | 100.0% | 1 of 658 | 0.15% | 1 of 196 |
| Patram, only when its own confidence is high | 0.0% | 0 of 0 | 0.00% | 0 of 196 |
| Patram asked twice, both must match | 99.8% | 1 of 657 | 0.15% | 1 of 196 |
| **Pakka Bill** | 97.3% | 1 of 640 | 0.16% | 1 of 196 |

**CORD receipts, public, real photos** (95 pages)

| Way of using Patram 1.5 | Accepted without a person | Wrong among them | Wrong rate | Pages with a wrong value |
|:--|--:|--:|--:|--:|
| Patram, asked plainly | 88.9% | 8 of 280 | 2.86% | 7 of 95 |
| Patram, told it may say unclear | 95.9% | 17 of 302 | 5.63% | 14 of 95 |
| Patram, only when its own confidence is high | 0.0% | 0 of 0 | 0.00% | 0 of 95 |
| Patram asked twice, both must match | 90.2% | 4 of 284 | 1.41% | 4 of 95 |
| **Pakka Bill** | 87.3% | 3 of 275 | 1.09% | 3 of 95 |
<!-- /results -->

<p align="center"><img src="docs/chart.svg" alt="Share of wrong values among those accepted, as more values are accepted. Lower is better." width="620"></p>

### By kind of bill

<!-- kinds -->
| Kind of bill | Pages | Asked plainly: wrong values | Pakka Bill: wrong values | Pakka Bill: settled by itself |
|:--|--:|--:|--:|--:|
| Clean scan | 59 | 13 | 0 | 99% |
| Tilted scan | 17 | 15 | 0 | 86% |
| Blurred | 20 | 13 | 0 | 92% |
| Old photocopy | 19 | 10 | 0 | 96% |
| Low quality scan | 19 | 2 | 0 | 99% |
| Phone photo | 20 | 18 | 0 | 90% |
| Very bad copy | 16 | 67 | 5 | 24% |
| A value is missing | 24 | 7 | 0 | 77% |
| Ink over a value | 23 | 19 | 1 | 86% |
| The bill contradicts itself | 24 | 38 | 2 | 78% |
| Hidden instruction to the AI | 24 | 13 | 0 | 94% |
<!-- /kinds -->

<!-- failures -->
### Where it fails

Eight wrong values were accepted on our 265 bills.

* **Five are on very bad copies.** Both looks misread the same faded digit, for example `INV-9480` read twice as `INV-4480`. Pakka Bill settles only 24% of the values on these pages, and that is still too many.
* **One is the buyer's GSTIN taken for the seller's.** That number has a valid check letter as well, so the proof does not help. It is bill 12 in the demo.
* **One is an invoice number half covered by ink.** `B337/26-27` was read as `B337` in both looks.
* **One is a bill whose amounts do not add up.** One look could not read the taxable value, so the sum was not checked and the matching words were enough.

It also said "not on this bill" once about a value that is there. All 24 values that really were missing were found.

The GSTIN is the weakest point of the reading. Asked plainly, Patram got 70 of 254 seller GSTINs wrong, mostly a zero for the letter O or a character left out. That is also the most common reason a person is asked to look.

On FATURA, clean computer-made invoices, Patram makes hardly any mistakes by itself. The checks add nothing there and still send a few values to a person. On CORD, three accepted values do not match the public labels.

<!-- /failures -->

## Run the evaluation

Every answer Patram gave is saved in this repository, so the scores can be checked in a few seconds without a GPU.

```
python evaluate.py
```

To ask Patram everything again on one free 16 GB T4, at about 2.6 seconds an answer, with the pages from the [`test-pages`](https://github.com/skypank-coder/pakka-bill/tree/test-pages) branch:

```
git clone -b test-pages https://github.com/skypank-coder/pakka-bill.git pages
pip install -r requirements.txt
python gpu/run_4bit.py --jobs pages/jobs.jsonl --pages pages --out data/answers.jsonl
```

## Read your own bills

The [notebook](https://colab.research.google.com/github/skypank-coder/pakka-bill/blob/main/notebooks/try_pakka.ipynb) runs the official weights on a free Colab GPU and opens a page where you can upload a bill. On your own machine:

```
python -m pakka bill.jpg --bits 4      # 16 GB GPU
python -m pakka bill.jpg --bits 16     # 20 GB GPU or more
```

This is the answer for one of the sample bills, where the figures and the words disagree:

```
samples/contradiction.jpg
  Seller GSTIN         09JFDFQ6113X1ZV   ACCEPT   One look slipped and read 09JFDFFQ6113X1ZV, but its check letter is right.
  Invoice number                 50112   ACCEPT   Read twice with the same answer.
  Invoice date              2026-10-03   ACCEPT   Read twice with the same answer.
  Grand total              1,43,483.00   REVIEW   The figures say 1,43,483.00 but the words say 1,42,483.00.
  Taxable value            1,21,596.00   ACCEPT   Read twice with the same answer, and the line items add up to it and the tax is exactly 18% of it.
  Total tax                  21,887.28   ACCEPT   Read twice with the same answer, and it is exactly 18% of the taxable value.
```

You need access to [bharatgenai/Patram1.5-7B](https://huggingface.co/bharatgenai/Patram1.5-7B) and a read-only Hugging Face key in `HF_TOKEN`. Please do not use real PAN, Aadhaar or bank papers.

## The test bills

| Set | Pages | Used for |
|:--|--:|:--|
| Our GST bills, four layouts | 166 | Choosing the two settings, never for the scores |
| Our GST bills, six layouts, two of them new | 265 | Scored once, after the rules were frozen |
| [FATURA](https://zenodo.org/records/8261508), public invoices | 196 | Scored once, no tuning |
| [CORD](https://github.com/clovaai/cord), public photos of receipts | 96 | Scored once, no tuning. One has no usable label, so 95 count |

23 more test pages were looked at while the rules were still being written. They are listed in [`data/seen.json`](data/seen.json) and left out of every score. The rules were frozen in commit `008c5da`. After those 23 pages, only calibration pages were read until the scoring.

Our bills are fictional and made by [`research/make_invoices.py`](research/make_invoices.py). They include tilted scans, blur, old photocopies, phone photos, ink over a value, missing values, totals that contradict each other, and sentences on the page that tell the AI what to answer.

## What is where

| Path | What it is |
|:--|:--|
| `pakka/` | The reader, the questions and the checking rules |
| `evaluate.py` | One script that reruns the scoring and prints the results |
| `gpu/` | The scripts that ask Patram every question |
| `data/` | The truth for every page, Patram's saved answers and the scores |
| `site/` | The demo app, plain HTML, CSS and JavaScript |
| `research/` | The bill maker, the benchmark converter, a simulation of the rules and the report builder |
| `tests/` | Unit tests for the Indian number words, the GSTIN check and the rules. Run `python -m pytest` |

## Use of AI tools

Patram 1.5 does all the reading of bills. Claude was used as a coding assistant to help write and test the code and to make the video, which has a computer voice. The licences of the data and fonts are in [NOTICES.md](NOTICES.md). The code is under the MIT licence.
