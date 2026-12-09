"""Per-athlete career pages, rendered in a process pool."""

from __future__ import annotations

import json
import os
import re
import unicodedata
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

import polars as pl

from alltimeathletics.analytics import _compute_athlete_analytics
from alltimeathletics.paths import TEMPLATE_DIR


def _athlete_slug(name: str | None, country: str | None, dob: date | None) -> str:
    """Stable slug for an athlete. Empty for relays/unknowns.

    Identity is ``(name, country, dob)``. We accent-fold the name and keep
    only ``[a-z0-9-]``; the country and dob suffixes disambiguate athletes
    who share the same display name. When ``dob`` is missing (a chunk of
    the older entries don't have one) we use ``"u"`` as a placeholder.
    Two distinct athletes with identical ``(name, country, "u")`` will
    collide — accept it, it's vanishingly rare and the page still shows
    every entry.
    """
    if not name:
        return ""
    base = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-zA-Z0-9]+", "-", base).strip("-").lower()
    if not base:
        return ""
    parts = [base, (country or "xxx").lower()]
    parts.append(dob.strftime("%Y%m%d") if dob else "u")
    return "-".join(parts)


# A row without an exact DOB joins an athlete who has one only if that athlete
# would have been between these ages (in years) at every such performance.
# Guards against merging two namesakes from different eras.
_ATTACH_MIN_AGE = 12
_ATTACH_MAX_AGE = 50
_DAYS_PER_YEAR = 365.25

_IDENTITY_KEYS = ["name", "country", "dob", "dob_precision"]


def _assign_athletes(df: pl.DataFrame) -> tuple[pl.DataFrame, dict[str, dict[str, Any]]]:
    """Add an ``athlete_slug`` column and return per-athlete header metadata.

    Larsson prints name, country and DOB on every row, but one athlete can
    appear under several countries (a change of allegiance: Merlene Ottey is
    JAM and SLO) or without a full DOB on some lists. Keying athletes on
    ``(name, country, dob)`` split those careers across pages, so identity is
    resolved in two steps:

    1. Rows with an exact (day-precision) DOB form one athlete per
       ``(name, dob)``, whatever the country. The athlete's country is the one
       with the most performances (ties: the most recent), which keeps the
       existing page URL for the bulk of their career.
    2. Rows with a year-only or missing DOB join a step-1 athlete when exactly
       one candidate shares their name and country, has the same birth year
       (for year-only DOBs), and would have been a plausible age at those
       performances. Otherwise they stay a separate athlete, as before.

    Relays (the "name" is a team) and nameless rows get ``""``.

    Returns the frame (row order unchanged) and a map from slug to
    ``{"country": str, "dob": str | None, "countries": list[str]}``.
    """
    is_person = (pl.col("family") != "relay") & pl.col("name").is_not_null()
    ids = (
        df.filter(is_person)
        .group_by(_IDENTITY_KEYS)
        .agg(
            pl.col("date").min().alias("first_date"),
            pl.col("date").max().alias("last_date"),
            pl.len().alias("n"),
        )
    )

    # Step 1: one athlete per (name, exact dob).
    exact = ids.filter(pl.col("dob_precision") == "day")
    persons = exact.group_by("name", "dob").agg(
        pl.col("country")
        .sort_by(
            ["n", "last_date", "country"],
            descending=[True, True, False],
            nulls_last=True,
        )
        .first()
        .alias("person_country"),
    )

    # Step 2: attach year-only / missing-DOB identities to a unique candidate.
    candidates = exact.select("name", "country", pl.col("dob").alias("cand_dob")).unique()
    age_days = pl.lit(_DAYS_PER_YEAR)
    attached = (
        ids.filter(pl.col("dob_precision").ne_missing("day"))
        .join(candidates, on=["name", "country"], how="inner")
        .filter(
            pl.col("dob").is_null() | (pl.col("dob").dt.year() == pl.col("cand_dob").dt.year()),
            (
                (pl.col("first_date") - pl.col("cand_dob")).dt.total_days()
                >= _ATTACH_MIN_AGE * age_days
            ).fill_null(True),
            (
                (pl.col("last_date") - pl.col("cand_dob")).dt.total_days()
                <= _ATTACH_MAX_AGE * age_days
            ).fill_null(True),
        )
        .filter(pl.len().over(_IDENTITY_KEYS) == 1)
        .select(*_IDENTITY_KEYS, pl.col("cand_dob").alias("person_dob"))
    )

    resolved = (
        ids.join(attached, on=_IDENTITY_KEYS, how="left", nulls_equal=True)
        .with_columns(
            pl.when(pl.col("dob_precision") == "day")
            .then(pl.col("dob"))
            .otherwise(pl.col("person_dob"))
            .alias("person_dob")
        )
        .join(
            persons.rename({"dob": "person_dob"}),
            on=["name", "person_dob"],
            how="left",
        )
        # Unattached identities keep their own country and (partial) dob.
        .with_columns(
            pl.coalesce("person_country", "country").alias("athlete_country"),
            pl.coalesce("person_dob", "dob").alias("athlete_dob"),
        )
        .with_columns(
            pl.struct("name", "athlete_country", "athlete_dob")
            .map_elements(
                lambda r: _athlete_slug(r["name"], r["athlete_country"], r["athlete_dob"]),
                return_dtype=pl.Utf8,
            )
            .alias("athlete_slug")
        )
    )

    out = df.join(
        resolved.select(*_IDENTITY_KEYS, "athlete_slug"),
        on=_IDENTITY_KEYS,
        how="left",
        nulls_equal=True,
        maintain_order="left",
    ).with_columns(
        pl.when(is_person)
        .then(pl.col("athlete_slug").fill_null(""))
        .otherwise(pl.lit(""))
        .alias("athlete_slug")
    )

    meta: dict[str, dict[str, Any]] = {}
    for r in (
        resolved.filter(pl.col("athlete_slug") != "")
        .group_by("athlete_slug")
        .agg(
            pl.col("athlete_country").first(),
            pl.col("athlete_dob").first(),
            pl.col("country").drop_nulls().unique().sort().alias("countries"),
        )
        .iter_rows(named=True)
    ):
        dob = r["athlete_dob"]
        meta[r["athlete_slug"]] = {
            "country": r["athlete_country"],
            "dob": str(dob) if dob is not None else None,
            "countries": r["countries"],
        }
    return out, meta


_W_EVENT_LABELS: dict[str, str] = {}


_W_EVENT_FAMILY: dict[str, str] = {}


_W_EVENT_DESCENDING: dict[str, bool] = {}


_W_WR_VALUES: dict[str, float] = {}


_W_COMMON: dict[str, Any] = {}


_W_FLAGS_JSON: str = ""


_W_OUT_DIR: str = ""


_W_TEMPLATE: Any = None


_W_FLAG_FN: Any = None


def _athlete_worker_init(
    event_labels: dict[str, str],
    event_family: dict[str, str],
    event_descending: dict[str, bool],
    wr_values: dict[str, float],
    template_dir: str,
    common: dict[str, Any],
    flags_json: str,
    out_dir: str,
) -> None:
    global _W_EVENT_LABELS, _W_EVENT_FAMILY, _W_EVENT_DESCENDING, _W_WR_VALUES
    global _W_COMMON, _W_FLAGS_JSON, _W_OUT_DIR, _W_TEMPLATE, _W_FLAG_FN
    from jinja2 import Environment, FileSystemLoader, StrictUndefined  # noqa: PLC0415

    from alltimeathletics.flags import ioc_to_emoji  # noqa: PLC0415

    _W_EVENT_LABELS = event_labels
    _W_EVENT_FAMILY = event_family
    _W_EVENT_DESCENDING = event_descending
    _W_WR_VALUES = wr_values
    _W_COMMON = common
    _W_FLAGS_JSON = flags_json
    _W_OUT_DIR = out_dir
    _W_FLAG_FN = ioc_to_emoji
    _W_TEMPLATE = Environment(
        loader=FileSystemLoader(template_dir),
        autoescape=True,
        undefined=StrictUndefined,
    ).get_template("athlete.html")


def _athlete_worker_task(
    task: tuple[str, dict[str, Any], list[dict[str, Any]], int, str],
) -> dict[str, Any]:
    """Render one athlete page and return its index record.

    Runs inside a worker process; reads only from module-level worker globals
    set by ``_athlete_worker_init``.  Writes the HTML file directly so we
    avoid pickling the rendered string back to the main process.
    """
    slug, meta, entries, n_events, sexes_label = task
    entries.sort(
        key=lambda e: (e["date"] or "0000-00-00", e["event_label"]),
        reverse=True,
    )
    for i, e in enumerate(entries):
        e["idx"] = i
    analytics = _compute_athlete_analytics(
        entries, _W_EVENT_LABELS, _W_EVENT_FAMILY, _W_EVENT_DESCENDING
    )
    # sort_keys so these maps serialise identically regardless of dict
    # iteration order — keeps athlete pages byte-reproducible across builds.
    _athlete_slugs = {e["event_slug"] for e in entries}
    wr_json = json.dumps(
        {s: v for s, v in _W_WR_VALUES.items() if s in _athlete_slugs},
        separators=(",", ":"),
        sort_keys=True,
    )
    event_family_json = json.dumps(
        {s: f for s, f in _W_EVENT_FAMILY.items() if s in _athlete_slugs},
        separators=(",", ":"),
        sort_keys=True,
    )
    event_descending_json = json.dumps(
        {s: d for s, d in _W_EVENT_DESCENDING.items() if s in _athlete_slugs},
        separators=(",", ":"),
        sort_keys=True,
    )
    athlete = {
        **meta,
        "n_entries": len(entries),
        "n_events": n_events,
        "sexes_label": sexes_label,
    }
    html = _W_TEMPLATE.render(
        **_W_COMMON,
        active_tab="athletes",
        athlete=athlete,
        entries_json=json.dumps(entries, separators=(",", ":")),
        analytics=analytics,
        wr_json=wr_json,
        event_family_json=event_family_json,
        event_descending_json=event_descending_json,
        flags_json=_W_FLAGS_JSON,
        flag=_W_FLAG_FN,
    )
    Path(_W_OUT_DIR, f"{slug}.html").write_text(html)
    best = analytics.get("best_entry") or {}
    cs = analytics.get("career_span")
    return {
        "slug": slug,
        "name": meta["name"],
        "country": meta["country"],
        "dob": meta["dob"],
        "primary_label": analytics.get("primary_label"),
        "best_mark_raw": best.get("mark_raw"),
        "best_mark_value": best.get("mark_value"),
        "best_rank": analytics.get("best_rank"),
        "career_start": cs[0] if cs else None,
        "career_end": cs[1] if cs else None,
        "n_events": analytics.get("n_events", 1),
        "n_entries": len(entries),
    }


def _render_athlete_pages(
    df: pl.DataFrame,
    out_dir: Path,
    *,
    common: dict[str, Any],
    event_labels: Mapping[str, str],
    event_sex: Mapping[str, str],
    event_family: Mapping[str, str],
    event_descending: Mapping[str, bool],
    wr_values: Mapping[str, float],
    main_section_by_slug: Mapping[str, str],
    flags_json: str,
    athlete_meta: Mapping[str, Mapping[str, Any]],
) -> tuple[int, list[dict[str, Any]]]:
    """Render one HTML per athlete with all their entries inlined.

    Per-athlete data is small (median 4 rows, p99 ~150) so we inline it
    into the HTML rather than spawning a 29k-file JSON sidecar. The
    template wires the inline JSON into Tabulator the same way the event
    page does, so sorting/filtering still feels identical.
    """
    out_dir.mkdir(parents=True, exist_ok=True)

    athletes_df = df.filter(pl.col("athlete_slug") != "")
    rows = athletes_df.select(
        "athlete_slug",
        "name",
        "country",
        "dob",
        "event_slug",
        "section",
        "rank",
        "mark_raw",
        "mark_value",
        "mark_annotation",
        "wind",
        "venue",
        "date",
        "position",
    ).to_dicts()

    entries_by_slug: dict[str, list[dict[str, Any]]] = {}
    events_by_slug: dict[str, set[str]] = {}
    sexes_by_slug: dict[str, set[str]] = {}
    meta_by_slug: dict[str, dict[str, Any]] = {}
    for r in rows:
        slug = r["athlete_slug"]
        if slug not in meta_by_slug:
            # Country/DOB come from identity resolution (``_assign_athletes``):
            # a merged athlete's rows may disagree on both.
            resolved = athlete_meta[slug]
            meta_by_slug[slug] = {
                "slug": slug,
                "name": r["name"],
                "country": resolved["country"],
                "dob": resolved["dob"],
                "other_countries": [c for c in resolved["countries"] if c != resolved["country"]],
            }
            entries_by_slug[slug] = []
            events_by_slug[slug] = set()
            sexes_by_slug[slug] = set()
        events_by_slug[slug].add(r["event_slug"])
        sexes_by_slug[slug].add(event_sex.get(r["event_slug"], "?"))
        entries_by_slug[slug].append(
            {
                "event_slug": r["event_slug"],
                "event_label": event_labels.get(r["event_slug"], r["event_slug"]),
                "section": r["section"],
                "rank": r["rank"],
                "mark_raw": r["mark_raw"],
                "mark_value": r["mark_value"],
                "wind": r["wind"],
                "venue": r["venue"],
                "date": str(r["date"]) if r["date"] is not None else None,
                "position": r["position"],
                # True iff this entry sits on the canonical (rank-1) sub-list
                # for its event. The chart only computes % of WR for these
                # rows — sub-lists like "indoor performances" can't be
                # compared against the outdoor WR.
                "is_main": r["section"] == main_section_by_slug.get(r["event_slug"]),
            }
        )

    tasks = [
        (
            slug,
            meta_by_slug[slug],
            entries_by_slug[slug],
            len(events_by_slug[slug]),
            ", ".join(sorted(sexes_by_slug[slug])),
        )
        for slug in meta_by_slug
    ]
    init_args = (
        dict(event_labels),
        dict(event_family),
        dict(event_descending),
        dict(wr_values),
        str(TEMPLATE_DIR),
        common,
        flags_json,
        str(out_dir),
    )
    n_workers = os.cpu_count() or 4
    chunksize = max(1, len(tasks) // (n_workers * 8))
    with ProcessPoolExecutor(
        max_workers=n_workers,
        initializer=_athlete_worker_init,
        initargs=init_args,
    ) as pool:
        index_records = list(pool.map(_athlete_worker_task, tasks, chunksize=chunksize))

    return len(meta_by_slug), index_records
