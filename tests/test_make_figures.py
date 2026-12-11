# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ioannis Valasakis <tungolcild@gmail.com>
"""ECG-trace documentation figures must carry a true amplitude and time scale."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
FIG_PATH = REPO / "scripts" / "make_figures.py"


def _load_figures():
    spec = importlib.util.spec_from_file_location("artefaux_make_figures", FIG_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_scale_bar_is_one_mv_and_one_second_in_data_units():
    figures = _load_figures()
    fig, ax = plt.subplots()
    try:
        figures._scale_bar(ax, x0=0.0, y0=-1.0)
        labels = {t.get_text() for t in ax.texts}
        assert {"1 mV", "1 s"} <= labels
        spans = {
            (round(float(np.ptp(line.get_xdata())), 9), round(float(np.ptp(line.get_ydata())), 9))
            for line in ax.get_lines()
        }
        assert (0.0, 1.0) in spans  # vertical bar: 1 mV tall
        assert (1.0, 0.0) in spans  # horizontal bar: 1 s wide
    finally:
        plt.close(fig)
