"""Server-rendered year bar chart (``charts._render_year_bars_svg``)."""

from __future__ import annotations

import re

import pytest

from alltimeathletics.charts import _MIN_LABEL_GAP_PX, _render_year_bars_svg

PLOT_LEFT, PLOT_RIGHT = 40, 548  # from the chart's fixed 560 px width and margins


def _svg(first: int, last: int) -> str:
    return _render_year_bars_svg(
        [{"year": y, "count": 1 + (y % 7)} for y in range(first, last + 1)]
    )


def _year_label_xs(svg: str) -> list[float]:
    return sorted(
        {float(x) for x, _ in re.findall(r'<text x="([\d.]+)" y="152"[^>]*>(\d+)</text>', svg)}
    )


@pytest.mark.parametrize(
    ("first", "last"),
    [(1958, 2026), (1948, 2011), (1978, 2026), (1979, 2010), (2020, 2026), (1900, 2026)],
)
def test_year_labels_never_overlap(first: int, last: int) -> None:
    xs = _year_label_xs(_svg(first, last))
    gaps = [b - a for a, b in zip(xs, xs[1:], strict=False)]
    assert all(g >= _MIN_LABEL_GAP_PX for g in gaps), (first, last, gaps)


def test_first_and_last_year_always_labelled() -> None:
    svg = _svg(1958, 2026)
    assert ">1958</text>" in svg
    assert ">2026</text>" in svg
    assert ">1960</text>" not in svg  # too close to 1958
    assert ">1970</text>" in svg


@pytest.mark.parametrize(("first", "last"), [(2018, 2019), (1958, 2026)])
def test_bars_stay_inside_the_plot(first: int, last: int) -> None:
    for x, w in re.findall(
        r'<rect class="bar" x="([\d.-]+)" y="[\d.]+" width="([\d.]+)"', _svg(first, last)
    ):
        assert float(x) >= PLOT_LEFT - 1e-6
        assert float(x) + float(w) <= PLOT_RIGHT + 1e-6


def test_single_year_renders_nothing() -> None:
    assert _svg(2020, 2020) == ""
