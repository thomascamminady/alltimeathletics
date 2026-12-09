# Audit & remaining work — 2026-06-08

A full read of the codebase, the rendered site, and the freshly-scraped data,
ranked by the project's priority order:
**(1) data accuracy → (2) simplicity & accessibility → (3) functionality.**

This supersedes the 2026-04-30 edition. Items resolved since then are listed at
the bottom so the history is visible. Last updated 2026-12-09.

---

## Tier 1 — data accuracy

All Tier 1 items (1.1 mislabeled `mhmaraok` section, 1.2 unsigned wind in
names, 1.3 non-deterministic top-mark holder, 1.4 near-future date gate) were
completed on 2026-06-08 — see the "Resolved" section below. 1.5 (year-only
DOBs) is documented in the README's schema notes.

---

## Tier 2 — simplicity & accessibility

All Tier 2 items (2.1 CI coverage, 2.2 README, 2.3 doc sprawl, 2.4 keyboard
table headers, 2.5 skip-link, 2.6 Open Graph tags, 2.7 touch-input borders)
were completed on 2026-06-08 — see the "Resolved" section below.

---

## Tier 3 — functionality

All Tier 3 items (3.1–3.6) are complete — see the "Resolved" section below.

---

## Resolved 2026-12-09 (CI reliability, repo size, athlete identity)

- ✅ **Weekly refresh broke for five weeks (2026-10-12 → 11-09).** With
  `requires-python = ">=3.13"` and no pin, uv picked Python 3.15 on the runner,
  where pyarrow 24 has no wheels; it recovered only because the runner image
  changed. Python is now pinned in `.python-version`.
- ✅ **The "nothing changed" gate never fired**: `manifest.json` carries the
  scrape timestamp, so `git diff data/` always differed and every run
  committed, released and redeployed. The refresh now compares the new
  parquet's content with the latest release and stops if they are equal.
- ✅ **Repository growth**: the ~10 MB parquet was committed every week
  (`.git` reached ~170 MB). Data now lives only on GitHub Releases; CI, the
  deploy and `make data` download it.
- ✅ **Site size vs the 1 GB Pages limit**: ~11 KB of identical JS was inlined
  into each of ~21.5k athlete pages. It is now `static/athlete.js`. The
  cache-busting hash covers every static file, not just `style.css`.
- ✅ **Split athlete careers**: athletes were keyed on `(name, country, dob)`,
  so 354 athletes who changed country (e.g. Merlene Ottey, JAM → SLO) had
  one page per country, and rows with a partial DOB formed separate athletes.
  `athletes._assign_athletes` merges them conservatively.
- ✅ Actions bumped off the deprecated Node 20 runtime; CI also checks
  `ruff format`; two new upstream date typos catalogued.

## Resolved 2026-07-20 (stop the maintenance treadmill)

The weekly cron kept going red on routine upstream churn. Root cause was not any
one bug but the *gate design*: several data-quality tests demanded an exact,
hand-maintained catalogue entry for every new Larsson quirk, so any new typo
blocked the data refresh and the deploy until a human catalogued it.

- ✅ **Gates are now budgeted, not exact** — see `tests/quality_policy.py` for
  the policy and the thresholds. Anomalies are warnings until there are enough
  of them to mean *our parser broke* rather than *the source page changed*. The
  asymmetry that makes this safe: a real regression (century pivot, layout
  change, tokenizer fault) produces anomalies by the hundred; a Larsson typo
  produces one or two.
- ✅ **`KNOWN_*` catalogues are documentation, not gates.** They annotate
  warnings for issues someone already investigated. They never need updating
  just to make CI pass, and catalogue drift (Larsson fixing a typo) only warns.
- ✅ **Anomalies stay visible** — the workflow republishes whatever it tolerated
  into the job summary, so relaxing the gates doesn't mean going blind.
- ✅ **Scrape address-family fallback.** The IPv4 pin added for GitHub runners
  is itself a failure mode when a host resolves only AAAA (EAFNOSUPPORT, which
  retrying never fixes — it took the 2026-07-13 run down). The client chain now
  falls back to an unpinned client on transport errors.

The real safety net is unchanged and needs no maintenance: the pipeline's
unparsed-ratio ceiling, the schema tests, frozen/active record bounds, and the
country-dominance checks all still fail loudly on genuine breakage.

## Resolved 2026-07-06 (weekly-cron fix)

The weekly update cron went red on this week's fresh scrape. Three distinct
upstream additions were behind it; the parser now recovers the real data
rather than dropping it, and the one unfixable typo is catalogued.

- ✅ **Dateless rows recovered.** Larsson added a batch of historical marks
  with only a venue and no date (e.g. Harry Reynolds' 44.64 at `Köln`). The
  parser dropped the whole row; it now keeps it with `date=None`, guarded so a
  *malformed* date fragment (`07.03.198`, `. .1996`) still fails rather than
  landing in the venue column. Recovered ~40 individual rows across
  `m_400ok`, `m10kroad`, `mpoleok`, `m_400hok`, `mhighok`, `m3000hok`,
  `mhammok`, `mjaveok`, plus the relay path (`m4x100ok`).
- ✅ **Two-line-wrapped rows reassembled.** Femke Bol's newly-hyphenated name
  ('Femke Bol-Broeders') overflows the fixed-width name column, wrapping
  country/dob/venue/date onto a second physical line. `_parse_block` now
  stashes the head line and merges it with its continuation (19 rows in
  `w_400ok` recovered).
- ✅ **Oslo `10.06.2002` date typo catalogued.** A block of 300m/400m en-route
  splits for 2024/25-era athletes is dated 2002 upstream (impossible ages 1–4;
  also drives two 1903/1905 century-pivot DOBs). The real date is unknowable,
  so the 12 rows are mirrored faithfully and added to `KNOWN_BAD_AGE_ROWS`.

## Resolved 2026-06-08 (this pass)

- ✅ **1.1** mhmaraok main list no longer mislabeled from a footnote `<H3>`
  legend (4,211 rows now `main list`).
- ✅ **1.2** Unsigned wind readings (`1.4`) parse as wind instead of bleeding
  into the athlete name (6 rows fixed; parquet-level guard added).
- ✅ **1.3** Deterministic tiebreaker (mark, then date, then name) for the
  top-mark holder and every representative-picking sort in
  `_compute_event_analytics`; first direct unit tests for that function.
- ✅ **1.4** `test_dates_make_sense` warns on near-future dates (≤1y) and only
  hard-fails far-future ones, so the weekly cron no longer breaks on routine
  upcoming-meet / one-year-typo noise.
- ✅ **2.1** CI runs the full `pytest` suite and lints `scripts/` (was 2 of 9
  test files; `scripts/` unlinted).
- ✅ **2.2** README refreshed (Tabulator→LiteTable/uPlot, current pages &
  modules, schema incl. `dob_precision` / nullable `rank`).
- ✅ **2.3** Implemented planning docs removed; one remaining-work source
  (audit.md + roadmap.md).
- ✅ **2.4** Sortable table headers are keyboard-operable with `aria-sort`.
- ✅ **2.5** Skip-to-main-content link added site-wide.
- ✅ **2.6** Open Graph + meta-description tags in `base.html`.
- ✅ **2.7** Filter inputs use 2px borders on coarse-pointer devices.
- ✅ **3.1** SQL playground caps rendered rows at 1,000 (full count still shown).
- ✅ **3.2** Analytics chart layers are deep-linkable (`?layers=`) + persisted.
- ✅ **3.3** Per-event "Download CSV" button (client-side from per-event JSON).
- ✅ **3.4** Homepage event grid grouped by category subheadings.
- ✅ **3.5** Mark-vs-age scatter has a "show all performances" toggle.
- ✅ **3.6** `site.py` split (1,642 → 478 lines) into paths / sql_examples /
  charts / analytics / athletes modules; behavior-neutral, fully tested.

## Resolved since 2026-04-30

- ✅ Athlete pages capped at ≥2 entries (was 29k pages / 638 MB → 21k / 471 MB).
- ✅ Card CSS consolidated into one base class + aliases.
- ✅ "View analytics" is now a real button next to the event H1.
- ✅ Tabulator replaced by LiteTable; charts migrated to uPlot.
- ✅ Relay dot-separated times (`3.07.41`) parse correctly (was 527 null marks).
- ✅ Bare finishing position no longer mis-parsed as a year-only DOB
  (was ~40 phantom implausible-age rows).
- ✅ Rank-omitted ancillary rows recovered with `rank=null` (mpoleok 5.93).
- ✅ `test_catalogued_typos_still_present` is existence-based (no longer
  time-fragile).
- ✅ Footer shows the build commit hash.
- ✅ WR / best-per-year chart lines extend to today.
