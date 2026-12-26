import re
import statistics
from collections import Counter

STOP = {"the", "a", "an", "and", "or", "to", "of", "for", "in", "with", "by", "it", "is", "my", "our"}


def norm(value):
    value = str(value or "").lower().replace("'ll", " will")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    words = [w for w in value.split() if w not in STOP]
    return " ".join(words)


def owner_norm(value):
    value = norm(value)
    aliases = {
        "we": "team",
        "team": "team",
        "all": "team",
        "the team": "team",
    }
    return aliases.get(value, value)


def acceptable_owners(case_id, expected):
    owners = [owner_norm(x) for x in expected]
    if case_id == "G20":
        owners = list(dict.fromkeys(owners + ["team", "we", "priya"]))
    return owners


def promise_similarity(a, b):
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    if na in nb or nb in na:
        return 0.9
    ta, tb = set(na.split()), set(nb.split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def match_commitments(expected, predicted, case_id, threshold=0.62):
    unmatched_p = list(predicted)
    tp = fp = fn = promise_matches = owner_matches = owner_mismatches = missing_owners = 0
    matches = []
    unmatched_e = list(expected)

    for exp in expected:
        best_i = None
        best_score = 0.0
        for i, pred in enumerate(unmatched_p):
            score = promise_similarity(exp["promise"], pred.get("promise", ""))
            if score > best_score:
                best_i, best_score = i, score
        if best_i is None or best_score < threshold:
            fn += 1
            matches.append({"expected": exp, "predicted": None, "promise_match": False, "owner_match": False})
            continue

        pred = unmatched_p.pop(best_i)
        promise_matches += 1
        owner_ok = owner_norm(pred.get("owner", "")) in acceptable_owners(
            case_id,
            exp.get("owners", [exp.get("owner", "")]),
        )
        if owner_ok:
            tp += 1
            owner_matches += 1
            matches.append({"expected": exp, "predicted": pred, "promise_match": True, "owner_match": True})
        else:
            fp += 1
            fn += 1
            if not pred.get("owner"):
                missing_owners += 1
            else:
                owner_mismatches += 1
            matches.append({"expected": exp, "predicted": pred, "promise_match": True, "owner_match": False})

    fp += len(unmatched_p)
    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "promise_matches": promise_matches,
        "owner_matches": owner_matches,
        "owner_mismatches": owner_mismatches,
        "missing_owners": missing_owners,
        "matches": matches,
    }


def metrics(result):
    tp, fp, fn = result["true_positives"], result["false_positives"], result["false_negatives"]
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    owner_den = result["promise_matches"]
    owner_accuracy = result["owner_matches"] / owner_den if owner_den else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "owner_accuracy": owner_accuracy}


def aggregate_case_results(cases):
    tp = sum(c["counts"]["true_positives"] for c in cases)
    fp = sum(c["counts"]["false_positives"] for c in cases)
    fn = sum(c["counts"]["false_negatives"] for c in cases)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    promise_matches = sum(c["counts"]["promise_matches"] for c in cases)
    owner_matches = sum(c["counts"]["owner_matches"] for c in cases)
    owner_accuracy = owner_matches / promise_matches if promise_matches else 0.0
    times = [c["execution_time"] for c in cases if c["status"] == "completed"]
    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "owner_accuracy": owner_accuracy,
        "average_response_time": sum(times) / len(times) if times else 0.0,
        "median_response_time": statistics.median(times) if times else 0.0,
        "failed_requests": sum(c["status"] == "failed" for c in cases),
    }
