# Commitment Evaluation Methodology

## Expected labels

The 20 rows in `datasets/gold/commitments_gold.csv` are the source of expected
case IDs, owners, promise counts and due phrases. G01-G08 are development/
regression cases. G09-G20 are the independent set and were not used to tune
production extraction logic.

## Prompt and matching

Every provider receives `prompt_v1.txt` and the same source text. Providers return:

```json
{"commitments":[{"owner":"...", "promise":"...", "due_phrase":"..."}]}
```

Deadline phrases are recorded but are not used for commitment/owner matching.

## Commitment matching

Predictions are matched one-to-one to expected commitments using normalized
promise text. Normalization lowercases text, replaces apostrophes/contracted
forms, removes punctuation and common stop words. A match requires:

- exact normalized text; or
- containment; or
- Jaccard token similarity of at least 0.62.

Greedy highest-similarity matching is used. A wrong or missing owner does not
make the commitment fully correct:

- True positive: promise matches and owner matches.
- False positive: unmatched prediction, or promise matched with wrong/missing owner.
- False negative: unmatched expected commitment, or promise matched with wrong/missing owner.

Owner accuracy is calculated among promise matches, excluding unmatched promises.
G20 additionally accepts `Team`, `We` and `Priya` as owner aliases because the gold
notes state that those interpretations are acceptable.

## Metrics

- Precision = TP / (TP + FP)
- Recall = TP / (TP + FN)
- F1 = harmonic mean of precision and recall
- Owner accuracy = owner matches / promise matches
- Average/median response time use completed requests only
- Failed requests are request/provider failures
- Invalid outputs are provider responses that cannot be parsed as the required JSON
- SKIPPED providers have no credentials and are not counted as failed or evaluated
