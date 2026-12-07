#!/usr/bin/env python
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ioannis Valasakis <tungolcild@gmail.com>
"""Import an independently run program's results sheet as a phase prediction directory.

The Glasgow Uni-G run returns the readers' sheet layout (one row per ECG; ``usable`` /
``unusable`` per displayed lead, ``yes``/``no`` repeat ECG, the ``GriAnalysed()`` status as
a comment). This writes ``predictions_{records,leads}.csv`` and ``run_manifest.json`` in the
common schema (``artefaux.bench_scoring.predictions_from_sheet``), so ``phase_report.py``
scores it like any other run. The manifest records the sheet's SHA-256 and the build that
produced it, as stated by the person who ran it; nothing is re-run here. Output stays private.

Usage::

    .venv/bin/python scripts/import_unig_sheet.py --sheet <artefaux85_set1_unig_results.csv> \\
        --phase phase1-set1-1.0 --version "30.4.4 (Debug, Windows 11)" \\
        --out out/phase1/predictions/unig_brian
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from artefaux.bench_scoring import LEAD_COLUMNS, RECORD_COLUMNS, predictions_from_sheet


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sheet", type=Path, required=True)
    parser.add_argument("--phase", required=True, help="bench_version, e.g. phase1-set1-1.0")
    parser.add_argument("--source", default="unig_brian")
    parser.add_argument("--version", required=True, help="program version as reported")
    parser.add_argument("--commit", default="not_reported", help="source revision, if known")
    parser.add_argument("--note", default="", help="how the run was made, for the manifest")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    raw = args.sheet.read_bytes()
    with args.sheet.open(newline="", encoding="utf-8") as fh:
        records, leads = predictions_from_sheet(
            csv.DictReader(fh),
            source=args.source,
            source_version=args.version,
            source_commit=args.commit,
            bench_version=args.phase,
        )
    args.out.mkdir(parents=True, exist_ok=True)
    for name, columns, rows in (
        ("predictions_records.csv", RECORD_COLUMNS, records),
        ("predictions_leads.csv", LEAD_COLUMNS, leads),
    ):
        with (args.out / name).open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
    manifest = {
        "tool": args.source,
        "version": args.version,
        "commit": args.commit,
        "imported_from": args.sheet.name,
        "inputs_sha256": hashlib.sha256(raw).hexdigest(),
        "bench_version": args.phase,
        "n_records": len(records),
        "n_errors": 0,
        "note": args.note,
    }
    (args.out / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Wrote {len(records)} records to {args.out}")


if __name__ == "__main__":
    main()
