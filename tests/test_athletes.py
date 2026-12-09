"""Athlete identity resolution (``athletes._assign_athletes``)."""

from __future__ import annotations

from datetime import date
from typing import Any

import polars as pl

from alltimeathletics.athletes import _assign_athletes


def _row(
    name: str | None,
    country: str,
    dob: date | None,
    when: date,
    *,
    precision: str | None = "day",
    family: str = "track_time",
) -> dict[str, Any]:
    return {
        "name": name,
        "country": country,
        "dob": dob,
        "dob_precision": precision if dob is not None else None,
        "date": when,
        "family": family,
        "mark_value": 10.0,
    }


def _frame(rows: list[dict[str, Any]]) -> pl.DataFrame:
    return pl.DataFrame(
        rows,
        schema={
            "name": pl.Utf8,
            "country": pl.Utf8,
            "dob": pl.Date,
            "dob_precision": pl.Utf8,
            "date": pl.Date,
            "family": pl.Utf8,
            "mark_value": pl.Float64,
        },
    )


def _slugs(df: pl.DataFrame) -> list[str]:
    out, _ = _assign_athletes(df)
    return out["athlete_slug"].to_list()


def test_change_of_allegiance_is_one_athlete() -> None:
    dob = date(1960, 5, 10)
    df = _frame(
        [
            _row("Merlene Ottey", "JAM", dob, date(1990, 7, 1)),
            _row("Merlene Ottey", "JAM", dob, date(1991, 7, 1)),
            _row("Merlene Ottey", "SLO", dob, date(2004, 7, 1)),
        ]
    )
    out, meta = _assign_athletes(df)
    slugs = set(out["athlete_slug"].to_list())
    # The country with the most performances wins, keeping the familiar URL.
    assert slugs == {"merlene-ottey-jam-19600510"}
    assert meta["merlene-ottey-jam-19600510"] == {
        "country": "JAM",
        "dob": "1960-05-10",
        "countries": ["JAM", "SLO"],
    }


def test_country_tie_goes_to_most_recent() -> None:
    dob = date(1990, 1, 2)
    df = _frame(
        [
            _row("A B", "KEN", dob, date(2010, 1, 1)),
            _row("A B", "BRN", dob, date(2015, 1, 1)),
        ]
    )
    assert set(_slugs(df)) == {"a-b-brn-19900102"}


def test_missing_dob_attaches_to_unique_plausible_athlete() -> None:
    dob = date(1990, 3, 4)
    df = _frame(
        [
            _row("Jo Doe", "USA", dob, date(2012, 6, 1)),
            _row("Jo Doe", "USA", dob, date(2013, 6, 1)),
            _row("Jo Doe", "USA", None, date(2011, 6, 1)),
        ]
    )
    assert set(_slugs(df)) == {"jo-doe-usa-19900304"}


def test_missing_dob_stays_apart_when_ambiguous() -> None:
    df = _frame(
        [
            _row("Jo Doe", "USA", date(1990, 3, 4), date(2012, 6, 1)),
            _row("Jo Doe", "USA", date(1991, 8, 9), date(2013, 6, 1)),
            _row("Jo Doe", "USA", None, date(2012, 6, 1)),
        ]
    )
    assert _slugs(df)[2] == "jo-doe-usa-u"


def test_missing_dob_stays_apart_from_namesake_of_another_era() -> None:
    df = _frame(
        [
            _row("Jo Doe", "USA", date(1995, 3, 4), date(2016, 6, 1)),
            _row("Jo Doe", "USA", None, date(1972, 6, 1)),  # before that athlete was born
        ]
    )
    assert _slugs(df)[1] == "jo-doe-usa-u"


def test_year_only_dob_needs_matching_birth_year() -> None:
    exact = date(1990, 3, 4)
    df = _frame(
        [
            _row("Jo Doe", "USA", exact, date(2012, 6, 1)),
            _row("Jo Doe", "USA", date(1990, 1, 1), date(2011, 6, 1), precision="year"),
            _row("Jo Doe", "USA", date(1985, 1, 1), date(2006, 6, 1), precision="year"),
        ]
    )
    assert _slugs(df) == [
        "jo-doe-usa-19900304",
        "jo-doe-usa-19900304",
        "jo-doe-usa-19850101",
    ]


def test_relays_and_nameless_rows_get_no_slug() -> None:
    df = _frame(
        [
            _row("USA", "USA", None, date(2012, 6, 1), family="relay"),
            _row(None, "USA", None, date(2012, 6, 1)),
        ]
    )
    assert _slugs(df) == ["", ""]


def test_frame_is_unchanged_apart_from_the_slug() -> None:
    df = _frame(
        [
            _row("Jo Doe", "USA", None, date(2011, 6, 1)),
            _row("USA", "USA", None, date(2012, 6, 1), family="relay"),
            _row("Jo Doe", "USA", date(1990, 3, 4), date(2012, 6, 1)),
        ]
    )
    out, _ = _assign_athletes(df)
    assert out.drop("athlete_slug").equals(df)
