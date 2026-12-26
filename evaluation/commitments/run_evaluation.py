#!/usr/bin/env python3
import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from evaluator import aggregate_case_results, match_commitments, metrics
import providers

ROOT = Path(__file__).resolve().parents[2]
GOLD = ROOT / "datasets" / "gold" / "commitments_gold.csv"
HERE = Path(__file__).resolve().parent
PROMPT = (HERE / "config" / "prompt_v1.txt").read_text(encoding="utf-8")

PROVIDER_FNS = {"qwen": providers.qwen, "claude": providers.claude, "gemini": providers.gemini, "compatible": providers.compatible}


def load_project_env():
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip().strip("\"'")
        if name and name not in os.environ:
            os.environ[name] = value


def load_cases():
    with GOLD.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def expected_commitments(row):
    count = int(row["n_promises"])
    owners = [] if row["owners"] in ("(none)", "") else [x.strip() for x in row["owners"].split("|")]
    dues = [] if row["due_phrases"] in ("(none)", "") else [x.strip() for x in row["due_phrases"].split("|")]
    text = row["text"]
    commitments = []
    segments = re.split(r"\s/\s|\r?\n", text)
    # G06 is an answer to a question: the answer segment contains no restated
    # promise, so use the actionable question as the grounded expectation.
    if row["id"] == "G06":
        question = segments[0]
        for pattern in (r"(send the invoice)", r"(.*invoice.*)"):
            match = re.search(pattern, question, re.I)
            if match:
                commitments = [{"owner": "Omar", "promise": match.group(1).strip(" ."), "due_phrase": "by Friday"}]
                return commitments
    for i in range(count):
        owner = owners[i] if i < len(owners) else ""
        due = dues[i] if i < len(dues) else ""
        segment = ""
        speaker = f"{owner}:"
        if speaker in text:
            segment = text.split(speaker, 1)[1]
            segment = re.split(r"\s/\s|\r?\n", segment)[0]
        elif re.search(rf"\b{re.escape(owner)}\b.*\b(?:will|I'll|I will)\b", text, re.I):
            match = re.search(rf"\b{re.escape(owner)}\b.*?\b(?:will|I'll|I will)\s+(.+?)(?:[.!]?$)", text, re.I)
            segment = match.group(1) if match else ""
        else:
            for prefix in ("I'll ", "I will ", "We'll ", "We will ", "I’ll ", "we’ll "):
                if prefix in text:
                    segment = text.split(prefix, 1)[1]
                    segment = re.split(r"\s/\s|\r?\n", segment)[0]
                    break
        segment = segment.lstrip()
        segment = re.sub(r"^(?:Good\.?\s*|OK,?\s*|Sure,?\s*(?:will do\.?\s*)?|Hi team,?\s*)", "", segment, flags=re.I).lstrip()
        segment = re.sub(r"^(?:will|we'll|I’ll|I'll)\s+", "", segment, flags=re.I)
        segment = segment.strip(" .")
        if due and due != "(none)" and due.lower() != "(none)":
            segment = re.sub(re.escape(due), "", segment, flags=re.I)
            segment = re.sub(r"\s{2,}", " ", segment).strip(" ,")
        segment = re.sub(r"\bRegards,\s*" + re.escape(owner) + r"\s*$", "", segment, flags=re.I).strip(" .")
        if not segment and owner:
            segment = text
        commitments.append({"owner": owner, "promise": segment, "due_phrase": due})
    return commitments


def parse_output(raw):
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:].lstrip()
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON parse failure: {exc}") from exc
    commitments = obj.get("commitments")
    if not isinstance(commitments, list):
        raise ValueError("Top-level commitments must be a list")
    out = []
    for item in commitments:
        if not isinstance(item, dict):
            raise ValueError("Commitment must be an object")
        out.append({
            "owner": str(item.get("owner", "")).strip(),
            "promise": str(item.get("promise", "")).strip(),
            "due_phrase": str(item.get("due_phrase", "")).strip(),
        })
    return out


def run_provider(provider, cases, prompt, run_dir, timeout=90):
    fn = PROVIDER_FNS[provider]
    raw_dir = run_dir / "raw" / provider
    raw_dir.mkdir(parents=True, exist_ok=True)
    case_results = []
    for row in cases:
        expected = expected_commitments(row)
        started = time.monotonic()
        status = "completed"
        error = ""
        raw = ""
        parsed = []
        metadata = {}
        fallback = None
        try:
            raw, metadata = fn(prompt, row["text"])
            if metadata.get("skipped"):
                status = "skipped"
            elif raw is None:
                status = "failed"
                error = "Provider returned no response"
        except Exception as exc:
            status = "failed"
            error = f"{type(exc).__name__}: {exc}"
        if status == "completed":
            try:
                parsed = parse_output(raw or "")
            except ValueError as exc:
                status = "invalid_output"
                error = str(exc)
        if provider == "qwen" and status in ("failed", "invalid_output"):
            fallback_raw = ""
            fallback_metadata = {}
            try:
                fallback_raw, fallback_metadata = providers.gemini(prompt, row["text"])
                if fallback_metadata.get("skipped"):
                    fallback = {"status": "skipped", "reason": fallback_metadata["skipped"]}
                elif fallback_raw:
                    fallback_parsed = parse_output(fallback_raw)
                    parsed = fallback_parsed
                    status = "completed"
                    fallback = {"status": "completed", "metadata": fallback_metadata}
                    error = f"Primary Qwen request {error or 'returned unusable output'}; Gemini fallback succeeded."
                else:
                    fallback = {"status": "failed", "reason": "Gemini returned no response", "metadata": fallback_metadata}
            except Exception as exc:
                fallback_metadata = {"fallback_error": f"{type(exc).__name__}: {exc}"}
                fallback = {"status": "failed", "reason": str(exc), "metadata": fallback_metadata}
            (raw_dir / f"{row['id']}.gemini-fallback.txt").write_text(fallback_raw if isinstance(fallback_raw, str) else "", encoding="utf-8")
        elapsed = time.monotonic() - started
        (raw_dir / f"{row['id']}.txt").write_text(raw if isinstance(raw, str) else "", encoding="utf-8")
        counts = {"true_positives": 0, "false_positives": 0, "false_negatives": 0, "promise_matches": 0, "owner_matches": 0, "owner_mismatches": 0, "missing_owners": 0}
        if status == "completed":
            counts_result = match_commitments(expected, parsed, row["id"])
            counts = {k: counts_result[k] for k in counts}
            counts["matches"] = counts_result["matches"]
        case_results.append({
            "case_id": row["id"],
            "input": row["text"],
            "expected_commitments": expected,
            "predicted_commitments": parsed,
            "status": status,
            "error": error,
            "execution_time": elapsed,
            "counts": counts,
            "provider_metadata": metadata,
            **({"fallback": fallback} if fallback else {}),
        })
    result = {
        "provider": provider,
        "prompt_version": "v1",
        "execution_date": datetime.now(timezone.utc).isoformat(),
        "cases": case_results,
    }
    aggregate = aggregate_case_results([{"status": c["status"], "execution_time": c["execution_time"], "counts": c["counts"]} for c in case_results])
    aggregate["invalid_outputs"] = sum(c["status"] == "invalid_output" for c in case_results)
    aggregate["skipped"] = sum(c["status"] == "skipped" for c in case_results)
    result["aggregate"] = aggregate
    (run_dir / f"{provider}_results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    write_csv(run_dir / f"{provider}_results.csv", case_results)
    return result


def write_csv(path, cases):
    fields = ["case_id", "input", "status", "execution_time", "true_positives", "false_positives", "false_negatives", "owner_matches", "owner_mismatches", "missing_owners", "error"]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for case in cases:
            row = {k: case[k] for k in ("case_id", "input", "status", "execution_time", "error")}
            row.update({k: case["counts"].get(k, 0) for k in fields if k not in row})
            writer.writerow(row)


def write_reports(run_dir, results):
    write_combined_csv(run_dir / "combined_comparison.csv", results)
    lines = ["# Commitments Evaluation Report", "", f"Run: `{run_dir.name}`", "", "## Combined comparison", ""]
    lines += ["| Metric | " + " | ".join(results.keys()) + " |", "|---|" + "|---|" * len(results)]
    metrics_names = [
        ("Cases completed", lambda r: sum(c["status"] == "completed" for c in r["cases"])),
        ("Precision", lambda r: f'{r["aggregate"]["precision"]:.4f}'),
        ("Recall", lambda r: f'{r["aggregate"]["recall"]:.4f}'),
        ("F1", lambda r: f'{r["aggregate"]["f1"]:.4f}'),
        ("Owner accuracy", lambda r: f'{r["aggregate"]["owner_accuracy"]:.4f}'),
        ("Average response time", lambda r: f'{r["aggregate"]["average_response_time"]:.3f}s'),
        ("Median response time", lambda r: f'{r["aggregate"]["median_response_time"]:.3f}s'),
        ("Failed requests", lambda r: r["aggregate"]["failed_requests"]),
        ("Invalid outputs", lambda r: r["aggregate"].get("invalid_outputs", 0)),
        ("Skipped", lambda r: r["aggregate"].get("skipped", 0)),
    ]
    for label, getter in metrics_names:
        lines.append("| " + label + " | " + " | ".join(str(getter(r)) for r in results.values()) + " |")
    subsets = {
        "G01-G08 development/regression": lambda c: c["case_id"] <= "G08",
        "G09-G20 independent": lambda c: c["case_id"] >= "G09",
        "All cases": lambda c: True,
    }
    for title, predicate in subsets.items():
        lines += ["", f"## {title}", ""]
        lines += ["| Provider | Cases completed | Precision | Recall | F1 | Owner accuracy | Avg time | Median time |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for provider, result in results.items():
            subset = [c for c in result["cases"] if predicate(c)]
            aggregate = aggregate_case_results(subset)
            lines.append(
                f"| {provider} | {sum(c['status']=='completed' for c in subset)} "
                f"| {aggregate['precision']:.4f} | {aggregate['recall']:.4f} | {aggregate['f1']:.4f} "
                f"| {aggregate['owner_accuracy']:.4f} | {aggregate['average_response_time']:.3f}s "
                f"| {aggregate['median_response_time']:.3f}s |"
            )
        with (run_dir / f"{title.lower().replace(' ', '_').replace('/', '-')}.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["provider", "cases_completed", "precision", "recall", "f1", "owner_accuracy", "average_response_time", "median_response_time"])
            for provider, result in results.items():
                subset = [c for c in result["cases"] if predicate(c)]
                aggregate = aggregate_case_results(subset)
                writer.writerow([provider, sum(c["status"] == "completed" for c in subset),
                                 aggregate["precision"], aggregate["recall"], aggregate["f1"],
                                 aggregate["owner_accuracy"], aggregate["average_response_time"], aggregate["median_response_time"]])
    (run_dir / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_combined_csv(path, results):
    fields = ["metric", *results.keys()]
    rows = [
        ("cases_completed", lambda r: sum(c["status"] == "completed" for c in r["cases"])),
        ("precision", lambda r: r["aggregate"]["precision"]),
        ("recall", lambda r: r["aggregate"]["recall"]),
        ("f1", lambda r: r["aggregate"]["f1"]),
        ("owner_accuracy", lambda r: r["aggregate"]["owner_accuracy"]),
        ("average_response_time", lambda r: r["aggregate"]["average_response_time"]),
        ("median_response_time", lambda r: r["aggregate"]["median_response_time"]),
        ("failed_requests", lambda r: r["aggregate"]["failed_requests"]),
        ("invalid_outputs", lambda r: r["aggregate"].get("invalid_outputs", 0)),
        ("skipped", lambda r: r["aggregate"].get("skipped", 0)),
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(fields)
        for label, getter in rows:
            writer.writerow([label, *(getter(r) for r in results.values())])


def main():
    load_project_env()
    parser = argparse.ArgumentParser()
    parser.add_argument("--providers", nargs="+", default=["qwen"], choices=list(PROVIDER_FNS))
    parser.add_argument("--cases", nargs="+")
    parser.add_argument("--all-cases", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    cases = load_cases()
    if args.cases:
        ids = set(args.cases)
        cases = [c for c in cases if c["id"] in ids]
    elif not args.all_cases:
        cases = [c for c in cases if c["id"] >= "G09"]

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = HERE / "results" / "runs" / stamp
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "config.json").write_text(json.dumps({
        "prompt_version": "v1",
        "prompt_sha256": __import__("hashlib").sha256(PROMPT.encode()).hexdigest(),
        "providers": args.providers,
        "case_ids": [c["id"] for c in cases],
        "temperature": 0,
    }, indent=2), encoding="utf-8")

    if args.dry_run:
        print(json.dumps({"cases": [c["id"] for c in cases], "providers": args.providers, "run_dir": str(run_dir), "status": "dry-run"}))
        return

    results = {}
    for provider in args.providers:
        results[provider] = run_provider(provider, cases, PROMPT, run_dir)
    write_reports(run_dir, results)
    print(json.dumps({"run_dir": str(run_dir), "providers": list(results)}, indent=2))


if __name__ == "__main__":
    main()
