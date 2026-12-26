#!/usr/bin/env python3
"""Download small samples of the public datasets listed in datasets/manifest.json.

    python scripts/fetch_datasets.py --list        # show what is in the manifest
    python scripts/fetch_datasets.py --dry-run     # show what would be downloaded
    python scripts/fetch_datasets.py               # download every entry with "fetch": true
    python scripts/fetch_datasets.py --only banking77 --rows 50

Uses only Python's standard library, so there is nothing to install. It talks to Hugging Face's
free "dataset viewer" web service (no account needed). Files go to datasets/samples/ (kept out of Git).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "datasets" / "manifest.json"
SAMPLES = ROOT / "datasets" / "samples"
BASE = os.environ.get("HF_DATASETS_SERVER", "https://datasets-server.huggingface.co").rstrip("/")
PAGE_SIZE = 100  # the service returns at most 100 rows per request
USER_AGENT = "omniflow-dataset-fetch/1"


class FetchError(Exception):
    pass


def get_json(path: str, params: dict[str, Any], retries: int = 3) -> dict[str, Any]:
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            detail = error.read()[:300].decode("utf-8", "replace")
            if error.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise FetchError(f"HTTP {error.code} from {path}. {detail}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            if attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise FetchError(f"Network problem: {error}. Check your internet connection.") from None
        except ValueError:
            raise FetchError(f"The answer from {path} was not valid JSON.") from None
    raise FetchError("Gave up after several tries.")


def pick_config(splits: dict[str, Any], split: str, wanted: str | None) -> str:
    entries = splits.get("splits", [])
    matching = [e for e in entries if e.get("split") == split and (wanted is None or e.get("config") == wanted)]
    if not matching:
        names = sorted({f"{e.get('config')}/{e.get('split')}" for e in entries}) or ["(none listed)"]
        raise FetchError(f"No '{split}' split found. Available (config/split): {', '.join(names)}")
    preferred = [e for e in matching if e.get("config") == "default"]
    return str((preferred or matching)[0]["config"])


def fetch_one(entry: dict[str, Any], rows_wanted: int) -> dict[str, Any]:
    dataset = entry["hf_id"]
    split = entry["split"]
    splits = get_json("/splits", {"dataset": dataset})
    config = pick_config(splits, split, entry.get("config"))

    SAMPLES.mkdir(parents=True, exist_ok=True)
    out_file = SAMPLES / f"{entry['key']}.jsonl"
    written = 0
    truncated_rows = 0
    total_rows: int | None = None
    offset = 0
    with out_file.open("w", encoding="utf-8", newline="\n") as handle:
        while written < rows_wanted:
            length = min(PAGE_SIZE, rows_wanted - written)
            page = get_json("/rows", {"dataset": dataset, "config": config, "split": split, "offset": offset, "length": length})
            total_rows = page.get("num_rows_total", total_rows)
            rows = page.get("rows", [])
            if not rows:
                break
            for item in rows:
                handle.write(json.dumps(item.get("row", {}), ensure_ascii=False) + "\n")
                written += 1
                if item.get("truncated_cells"):
                    truncated_rows += 1
            offset += len(rows)
            if total_rows is not None and offset >= total_rows:
                break
            time.sleep(0.3)  # be polite to the free service

    digest = hashlib.sha256(out_file.read_bytes()).hexdigest()
    meta = {
        "key": entry["key"],
        "source_page": f"https://huggingface.co/datasets/{dataset}",
        "config": config,
        "split": split,
        "rows_written": written,
        "rows_in_split": total_rows,
        "rows_with_cut_off_cells": truncated_rows,
        "license_as_listed_in_manifest": entry.get("license"),
        "license_note": entry.get("license_note"),
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sha256": digest,
    }
    (SAMPLES / f"{entry['key']}.meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--only", default="", help="comma-separated keys")
    parser.add_argument("--rows", type=int, default=0, help="override how many rows to download")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entries: list[dict[str, Any]] = manifest["datasets"]

    if args.list:
        for e in entries:
            print(f"{e['key']:<20} {e['hf_id']}")
            print(f"{'':<20} license: {e['license']}")
            print(f"{'':<20} feature: {e['feature']}")
            print(f"{'':<20} status:  {e['status']}\n")
        for e in manifest.get("own_data", []):
            print(f"{e['key']:<20} (our own data) {e['file']}\n{'':<20} feature: {e['feature']}\n")
        return 0

    wanted = {k.strip() for k in args.only.split(",") if k.strip()}
    unknown = wanted - {e["key"] for e in entries}
    if unknown:
        print(f"Unknown key(s): {', '.join(sorted(unknown))}. Use --list to see valid keys.")
        return 1
    chosen = [e for e in entries if (e["key"] in wanted if wanted else e.get("fetch"))]

    if args.dry_run:
        for e in chosen:
            print(f"would download {args.rows or e['rows']} rows of {e['hf_id']} ({e['split']} split)")
        return 0

    failures = 0
    for e in chosen:
        count = args.rows or int(e["rows"])
        print(f"Downloading {count} rows of {e['hf_id']} ({e['split']}) ...")
        try:
            meta = fetch_one(e, count)
            note = f", {meta['rows_with_cut_off_cells']} row(s) had cut-off cells" if meta["rows_with_cut_off_cells"] else ""
            print(f"  OK   {meta['rows_written']} rows -> datasets/samples/{e['key']}.jsonl (split has {meta['rows_in_split']} rows){note}")
        except FetchError as error:
            failures += 1
            print(f"  FAIL {error}")
        except OSError as error:
            failures += 1
            print(f"  FAIL could not write the file: {error}")

    print("\nDone." if not failures else f"\n{failures} download(s) failed. Nothing else was affected.")
    print("Reminder: update the 'status' of each dataset in datasets/manifest.json and datasets/README.md after you really use it.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
