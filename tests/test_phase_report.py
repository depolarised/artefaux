# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ioannis Valasakis <tungolcild@gmail.com>
"""The phase report's pre-registered sensitivity rows, on fabricated runs."""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
from pathlib import Path

from artefaux.bench_scoring import LEAD_COLUMNS, RECORD_COLUMNS
from artefaux.review_coding import DISPLAYED_LEADS

REPO = Path(__file__).resolve().parents[1]
PHASE = "phase-test"
CODES = ("REV-001", "REV-002", "REV-003")


def _load_report():
    spec = importlib.util.spec_from_file_location(
        "artefaux_phase_report", REPO / "scripts" / "reports" / "phase_report.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(path: Path, columns, rows) -> None:
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def _run_dir(
    root: Path, source: str, repeats: dict[str, bool], native: dict[str, str] | None = None
) -> None:
    run = root / source
    run.mkdir(parents=True)
    records, leads = [], []
    for code in CODES:
        cells = ["1", PHASE, code, source, "0.1", "abc", str(repeats[code]).lower()]
        cells += ["partial", "full", (native or {}).get(code, ""), "", "5"]
        records.append(dict(zip(RECORD_COLUMNS, cells, strict=True)))
        for lead in DISPLAYED_LEADS:
            label = "good"
            row = [code, source, lead, "false", label, "0.9"]
            leads.append(dict(zip(LEAD_COLUMNS, row, strict=True)))
    _write(run / "predictions_records.csv", RECORD_COLUMNS, records)
    _write(run / "predictions_leads.csv", LEAD_COLUMNS, leads)
    manifest = {"version": "0.1", "commit": "abcdef0", "inputs_sha256": "0" * 64}
    (run / "run_manifest.json").write_text(json.dumps(manifest))


def _args(tmp_path: Path) -> argparse.Namespace:
    coding = tmp_path / "coding.csv"
    columns = ("blind_code", "reader", "unusable_leads", "usable_section", "overall")
    columns += ("repeat_ecg", "not_noise", "source")
    rows = []
    for reader in ("PWM", "DTC"):
        rows.append(dict(zip(columns, ("REV-001", reader, "", "full", "analysable"), strict=False)))
        rows.append(dict(zip(columns, ("REV-002", reader, "", "full", "analysable"), strict=False)))
        rows.append(
            dict(zip(columns, ("REV-003", reader, "", "none", "not_analysable"), strict=False))
        )
    for row in rows:
        row.update(repeat_ecg=str(row["overall"] == "not_analysable"), not_noise="", source="auto")
    _write(coding, columns, rows)
    key = tmp_path / "key.csv"
    _write(key, ("blind_code", "group"), [{"blind_code": c, "group": "real_noise"} for c in CODES])
    predictions = tmp_path / "predictions"
    # signalguard rejects a kept record, and rejects the record the readers repeat.
    _run_dir(predictions, "signalguard", {"REV-001": True, "REV-002": False, "REV-003": True})
    _run_dir(predictions, "unig", {"REV-001": False, "REV-002": False, "REV-003": False})
    return argparse.Namespace(
        phase=PHASE,
        coding=coding,
        key=key,
        predictions=predictions,
        sources=["signalguard", "unig"],
        coding_verified=False,
    )


def test_reject_not_propagated_row_changes_only_the_program_side(tmp_path):
    report = _load_report()
    results = report.build(_args(tmp_path))

    primary = results["primary"]["signalguard"]["P1_all"]["counts"]
    assert (primary["tp"], primary["fp"], primary["fn"]) == (8, 8, 0)

    row = results["sensitivity"]["reject_not_propagated"]["signalguard"]
    counts = row["P1_all"]["counts"]
    # The lead rows mark nothing; the readers' repeat still makes REV-003 8 unusable units.
    assert (counts["tp"], counts["fp"], counts["fn"]) == (0, 0, 8)
    assert row["P2"] == results["primary"]["signalguard"]["P2"]


def test_primary_endpoint_is_unchanged_and_rows_are_in_the_table(tmp_path):
    report = _load_report()
    results = report.build(_args(tmp_path))
    text = report.markdown(results)
    assert "signalguard, reject not propagated" in text
    assert "Uni-G, reject not propagated" in text
    assert "signalguard, borderline = unusable" in text
    primary = results["primary"]["signalguard"]["P1_all"]["counts"]
    # P1 keeps the pre-registered rule: a rejected record counts all 8 leads unusable.
    assert primary["fp"] == 8


def test_a_run_without_runtimes_reports_none_and_renders(tmp_path):
    report = _load_report()
    args = _args(tmp_path)
    path = args.predictions / "unig" / "predictions_records.csv"
    with path.open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    for row in rows:
        row["runtime_ms"] = ""
    _write(path, RECORD_COLUMNS, rows)
    results = report.build(args)
    assert results["runs"]["unig"]["runtime_ms_median"] is None
    assert "not reported" in report.markdown(results)


def test_borderline_row_scores_the_signalguard_version_being_reported(tmp_path):
    report = _load_report()
    args = _args(tmp_path)
    # A later signalguard run that repeats nothing; the "signalguard" run (an older version)
    # rejects REV-001 and REV-003. The borderline row must score the requested version.
    _run_dir(args.predictions, "signalguard_v040", dict.fromkeys(CODES, False))
    args.sources = ["signalguard_v040", "unig"]
    results = report.build(args)
    row = results["sensitivity"]["signalguard_borderline_unusable"]
    assert row == results["primary"]["signalguard_v040"]
    assert "signalguard v0.4.0, borderline = unusable" in report.markdown(results)


def test_crashes_excluded_drops_crashed_records_from_both_programs(tmp_path):
    report = _load_report()
    args = _args(tmp_path)
    # Uni-G's analysis crashed on REV-003 (status 1101) and returned a repeat for it.
    import shutil

    shutil.rmtree(args.predictions / "unig")
    _run_dir(
        args.predictions,
        "unig",
        {"REV-001": False, "REV-002": False, "REV-003": True},
        native={c: "Comment: status = 0" for c in CODES} | {"REV-003": "Comment: status = 1101"},
    )
    results = report.build(args)
    assert results["crashes"] == {"signalguard": [], "unig": ["REV-003"]}
    row = results["sensitivity"]["crashes_excluded"]
    assert row["records"] == ["REV-003"]
    for src in ("signalguard", "unig"):
        assert row[src]["P2"]["specificity"]["n"] == 2  # REV-001, REV-002 kept
        assert row[src]["P1_all"]["counts"]["tp"] + row[src]["P1_all"]["counts"]["fn"] == 0
    # The primary analysis still scores the crash: its repeat rejects all 8 leads.
    assert results["primary"]["unig"]["P1_all"]["counts"]["tp"] == 8
    assert "paired" in row
    text = report.markdown(results)
    assert "Uni-G, crashed ECGs excluded" in text
    assert "REV-003" in text


def test_no_crash_means_no_crash_row_change(tmp_path):
    report = _load_report()
    results = report.build(_args(tmp_path))
    assert results["crashes"] == {"signalguard": [], "unig": []}
    row = results["sensitivity"]["crashes_excluded"]
    assert row["records"] == []
    assert row["signalguard"] == results["primary"]["signalguard"]


def test_winners_mark_only_intervals_that_leave_out_zero():
    report = _load_report()
    paired = {
        "lead_sensitivity": {"difference": 0.6, "lo": 0.4, "hi": 0.8},  # first better
        "lead_specificity": {"difference": -0.02, "lo": -0.04, "hi": -0.01},  # second better
        "record_sensitivity": {"difference": 0.1, "lo": -0.1, "hi": 0.3},  # includes zero
        "record_specificity": {"difference": 0.0, "lo": 0.0, "hi": 0.0},  # one ECG / degenerate
    }
    assert report._winners(paired, "signalguard", "unig") == {
        "lead_sensitivity": "signalguard",
        "lead_specificity": "unig",
    }
    assert report._winners({"lead_sensitivity": {"difference": None}}, "a", "b") == {}


def test_primary_table_bolds_the_better_program_and_says_so(tmp_path):
    report = _load_report()
    results = report.build(_args(tmp_path))
    ((pair, _),) = results["paired"].items()
    results["paired"][pair]["lead_sensitivity"].update(difference=0.5, lo=0.3, hi=0.7)
    text = report.markdown(results)
    primary = text.split("## Primary endpoints")[1].split("\n## ")[0]
    sg_row = next(line for line in primary.splitlines() if line.startswith("| signalguard |"))
    ug_row = next(line for line in primary.splitlines() if line.startswith("| Uni-G |"))
    assert sg_row.split("|")[2].strip().startswith("**")
    assert "**" not in ug_row
    assert "Bold: the program with the higher value" in primary


def test_primary_table_states_when_nothing_is_bold(tmp_path):
    report = _load_report()
    results = report.build(_args(tmp_path))
    for m in next(iter(results["paired"].values())).values():
        if isinstance(m, dict):
            m.update(lo=-0.1, hi=0.1)
    primary = report.markdown(results).split("## Primary endpoints")[1].split("\n## ")[0]
    assert "**" not in primary
    assert "No 95% CI of a paired difference leaves out zero" in primary


def test_crash_rows_take_emphasis_from_their_own_paired_interval(tmp_path):
    report = _load_report()
    results = report.build(_args(tmp_path))
    ce = results["sensitivity"]["crashes_excluded"]
    ce["paired"]["lead_specificity"].update(difference=-0.3, lo=-0.5, hi=-0.1)
    text = report.markdown(results)
    row = next(line for line in text.splitlines() if line.startswith("| Uni-G, crashed ECGs"))
    assert row.split("|")[3].strip().startswith("**")
    assert "Crashed-ECGs rows: Bold:" in text
