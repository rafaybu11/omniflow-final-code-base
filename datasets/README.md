# Datasets used by OmniFlow

This folder answers three questions for every dataset: **where did it come from, what is its license, and which feature does it test.**

**In plain words:** a dataset is a set of examples with the right answers written down, like an exam with an answer key.
We are not training any model. The models come ready-made. We use datasets to **test** the app and to record how well it does.

## The list (keep this table honest)

| Pack | Where it comes from | License (as shown on its page) | Feature it tests | Status |
|---|---|---|---|---|
| `gold/commitments_gold.csv` | Written by us: 20 hand-written messages with an answer key | Ours | **Commitments**: finds promises, owners and deadline words; does not invent decisions | written, not yet run |
| `samples/banking77` | Hugging Face: `PolyAI/banking77` (100 rows) | CC BY 4.0 (credit required) | **Support**: realistic customer messages, with 77 labelled intents | fetched 2026-12-23, not yet used in a test |
| `samples/bitext_support` | Hugging Face: `bitext/Bitext-customer-support-llm-chatbot-training-dataset` (100 rows) | CDLA-Sharing 1.0 | **Support**: questions with reference answers. The data is synthetic (generated). | fetched 2026-12-23, not yet used in a test |
| `samples/blender_duplicates` | Hugging Face: `mano-wii/blender_duplicates` (100 rows) | Apache-2.0 in the page header; the card text points to another link | **Knowledge Mesh**: "have we seen this problem before?" (needs memory search switched on first) | fetched 2026-12-23, not yet used in a test; license to re-check |

**Status words:** `planned` -> `fetched` -> `used in a test on <date>, result in <file>`. Only write "used" after you really ran a test with it.

## Left out on purpose
- **Quora duplicate questions:** no license is shown on its card, and the data comes from Quora's Kaggle contest.
- **AMI meetings:** audio, very large. Possible later for the speech-to-text test.
- **MeetingBank and the customer-support-tickets set:** non-commercial when last seen, and not re-checked.
- **chronos_datasets:** license is "other" and differs per part. Only needed for the forecasting test.

## Rules for this folder
1. **Only public data and data we wrote ourselves.** Never put real customer messages, emails or call notes in here.
2. **Write down the license before using a dataset.** Re-read it on the dataset's own page, because pages change.
3. **"NC" (non-commercial) data is fine for the school project but must never be used in something that is sold.**
4. **Give credit.** For CC BY datasets, put the dataset name, its link and the citation shown on its page in the report.
5. **Downloaded data stays out of Git** (`samples/` is ignored). Only this README, the manifest and our own gold files are committed.
6. This is not legal advice. If unsure, ask your supervisor.

## How to use it
Run these from the project's main folder (they only need Python and an internet connection; nothing to install):

```
python scripts/check_gold.py                 # checks the answer key file for typing mistakes
python scripts/fetch_datasets.py --list      # shows what is in manifest.json
python scripts/fetch_datasets.py             # downloads the small samples into datasets/samples/
```
If `python` is not recognised on Windows, try `py` instead.

Each download also writes a `.meta.json` file next to it with the source page, the date, the row count, the license as listed in the manifest, and a fingerprint (sha256) of the file.

## The answer key (`gold/commitments_gold.csv`)
- One row per test message. `owners` and `due_phrases` list one entry per promise, separated by ` | `. `(none)` means nothing is expected.
- `due_phrases` are the exact words the AI should copy as the deadline. The app then turns those words into a date with its own tested code, so we test the AI (did it copy the words?) and the date maths separately.
- These are hand-written examples, not real messages. Read through them and change anything you disagree with. A good answer key is yours.

## Credits (fill in the citation text from each dataset's page before the report)
- PolyAI/banking77: https://huggingface.co/datasets/PolyAI/banking77 (CC BY 4.0). Citation: copy it from the page.
- Bitext customer support: https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset (CDLA-Sharing 1.0). Citation: copy it from the page.
- mano-wii/blender_duplicates: https://huggingface.co/datasets/mano-wii/blender_duplicates (see license note above).
