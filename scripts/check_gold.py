#!/usr/bin/env python3
"""Checks datasets/gold/commitments_gold.csv for mistakes in the file itself (not in the AI).

    python scripts/check_gold.py

Rules: owners and due_phrases hold one entry per promise, separated by ' | '. Use (none) for "nothing".
"""
import csv
import sys
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "datasets" / "gold" / "commitments_gold.csv"
HEADER = ["id", "text", "n_promises", "owners", "due_phrases", "n_decisions", "notes"]
NONE = "(none)"


def parts(value: str) -> list[str]:
    return [p.strip() for p in value.split("|")]


def main() -> int:
    problems: list[str] = []
    with PATH.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, [])
        if header != HEADER:
            print(f"FAIL header is {header}, expected {HEADER}")
            return 1
        seen: set[str] = set()
        count = 0
        total_promises = 0
        for line_no, row in enumerate(reader, start=2):
            count += 1
            if len(row) != len(HEADER):
                problems.append(f"line {line_no}: {len(row)} columns instead of {len(HEADER)}")
                continue
            rid, text, n_promises, owners, phrases, n_decisions, _ = [c.strip() for c in row]
            if rid in seen:
                problems.append(f"line {line_no}: duplicate id {rid}")
            seen.add(rid)
            if not text or "\n" in text:
                problems.append(f"{rid}: text is empty or has a line break")
            if not (n_promises.isdigit() and n_decisions.isdigit()):
                problems.append(f"{rid}: n_promises and n_decisions must be whole numbers")
                continue
            n = int(n_promises)
            total_promises += n
            if n == 0:
                if owners != NONE or phrases != NONE:
                    problems.append(f"{rid}: with 0 promises, owners and due_phrases must both be {NONE}")
            else:
                if len(parts(owners)) != n:
                    problems.append(f"{rid}: {n} promises but {len(parts(owners))} owners")
                if len(parts(phrases)) != n:
                    problems.append(f"{rid}: {n} promises but {len(parts(phrases))} due_phrases")
                for phrase in parts(phrases):
                    if phrase != NONE and phrase.lower() not in text.lower():
                        problems.append(f"{rid}: due phrase '{phrase}' does not appear in the text")
    if problems:
        print("PROBLEMS FOUND:")
        for p in problems:
            print("  -", p)
        return 1
    print(f"OK   {count} cases, {total_promises} promises expected in total, no mistakes found in the file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
