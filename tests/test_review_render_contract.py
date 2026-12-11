"""Review-set renders: overflow at standard gain, no deprecated banner keyword.

signalpaper 0.3.0 made ``show_clipping_banner=False`` a FutureWarning (the ``clipped`` label can no
longer be hidden; overflow pages draw none). The confirmed presentation for both review sets is
strip8 overflow at 25 mm/s and 10 mm/mV, so every review render passes ``clip_waveform=False``.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
REVIEW_RENDERERS = ("generate_review_set.py", "generate_benchmark.py")


def _calls(path: Path):
    tree = ast.parse(path.read_text(), filename=str(path))
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call)]


def _name(call: ast.Call) -> str:
    f = call.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")


def test_no_script_passes_the_deprecated_banner_keyword():
    offenders = [
        f"{path.relative_to(SCRIPTS)}:{call.lineno}"
        for path in sorted(SCRIPTS.rglob("*.py"))
        for call in _calls(path)
        if any(kw.arg == "show_clipping_banner" for kw in call.keywords)
    ]
    assert offenders == []


@pytest.mark.parametrize("script", REVIEW_RENDERERS)
def test_review_renders_overflow(script):
    renders = [c for c in _calls(SCRIPTS / script) if _name(c) == "render_pdf_multipage"]
    assert renders, f"{script} no longer calls render_pdf_multipage"
    for call in renders:
        clip = {kw.arg: kw.value for kw in call.keywords}.get("clip_waveform")
        assert isinstance(clip, ast.Constant) and clip.value is False, f"{script}:{call.lineno}"
