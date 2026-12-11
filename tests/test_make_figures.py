# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ioannis Valasakis <tungolcild@gmail.com>
"""ECG-trace documentation figures must carry a true amplitude and time scale."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pytest  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
FIG_PATH = REPO / "scripts" / "make_figures.py"


def _load_figures():
    spec = importlib.util.spec_from_file_location("artefaux_make_figures", FIG_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def figures():
    return _load_figures()


def _render(figures, fn_name, tmp_path, monkeypatch):
    """Run a figure function and return its Axes (intercepting plt.close)."""
    captured = []
    monkeypatch.setattr(figures.plt, "close", lambda fig: captured.append(fig))
    getattr(figures, fn_name)(tmp_path)
    assert len(captured) == 1
    return captured[0].axes[0]


def _bars(ax):
    two_point = [ln for ln in ax.get_lines() if len(ln.get_xdata()) == 2]
    vertical = [ln for ln in two_point if np.ptp(ln.get_xdata()) == 0]
    horizontal = [ln for ln in two_point if np.ptp(ln.get_ydata()) == 0]
    return vertical, horizontal


def test_snr_ladder_traces_are_unscaled_mv(figures, tmp_path, monkeypatch):
    # The bar is only honest if the traces are plotted in true mV: the top trace (offset 0)
    # must equal mix_lead's output for the same seeds, sample for sample.
    ax = _render(figures, "fig_snr_ladder", tmp_path, monkeypatch)
    lead = figures.synthetic_parent_signal(seed=1)[6]
    noise = figures.motion_trace(lead.size, 500, np.random.default_rng(0))
    top_snr = sorted(figures.SNR_LADDER_DB, reverse=True)[0]
    expected = figures.mix_lead(lead, noise, top_snr).signal
    traces = [ln for ln in ax.get_lines() if len(ln.get_xdata()) > 2]
    np.testing.assert_allclose(traces[0].get_ydata(), expected)


def test_snr_ladder_has_true_scale_bar_clear_of_traces(figures, tmp_path, monkeypatch):
    ax = _render(figures, "fig_snr_ladder", tmp_path, monkeypatch)
    assert "synthetic" in ax.get_title()
    vertical, horizontal = _bars(ax)
    assert [round(float(np.ptp(ln.get_ydata())), 9) for ln in vertical] == [1.0]  # 1 mV
    assert [round(float(np.ptp(ln.get_xdata())), 9) for ln in horizontal] == [1.0]  # 1 s
    assert {"1 mV", "1 s"} <= {t.get_text() for t in ax.texts}
    traces = [ln for ln in ax.get_lines() if len(ln.get_xdata()) > 2]
    bar_top = max(ln.get_ydata().max() for ln in vertical)
    assert bar_top < min(ln.get_ydata().min() for ln in traces)  # no overlap with any trace
    y0, y1 = ax.get_ylim()
    assert y0 <= min(ln.get_ydata().min() for ln in vertical + horizontal) and bar_top <= y1


def test_overload_example_is_labelled_synthetic_with_mv_axis(figures, tmp_path, monkeypatch):
    # No scale bar here: the y axis carries labelled mV ticks, and the time axis starts at 0.
    ax = _render(figures, "fig_overload_example", tmp_path, monkeypatch)
    assert "synthetic" in ax.get_title()
    assert "(mV)" in ax.get_ylabel()
    assert ax.get_xlim()[0] >= -1.0  # no empty pre-recording time on a labelled time axis
