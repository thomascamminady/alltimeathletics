// Athlete career page: chart + table. Loaded as a static file so the ~11 KB
// of code is cached once instead of being inlined into ~21k athlete pages.
// The page defines the data globals before this script runs:
// ENTRIES, SITE_ROOT, WR_VALUES, EVENT_FAMILY, EVENT_DESCENDING, DOB.

// ---- Chart state ----
const state = { mode: "single", eventSlug: null, xAxis: "year", yMode: "mark" };
const PALETTE = ["#4c78a8","#f58518","#e45756","#72b7b2","#54a24b","#eeca3b","#b279a2","#ff9da6","#9d755d","#bab0ac"];
const CHART_HEIGHT = 280;
let _uplot = null;
const _container = document.getElementById("perf-chart");

function ageAt(dobStr, perfStr) {
  if (!dobStr || !perfStr) return null;
  const age = (new Date(perfStr) - new Date(dobStr)) / (365.25 * 86400000);
  return (age >= 10 && age <= 70) ? age : null;
}

function fracYear(dateStr) {
  if (!dateStr) return null;
  const t = new Date(dateStr);
  if (isNaN(t)) return null;
  const y = t.getUTCFullYear();
  const yStart = Date.UTC(y, 0, 1);
  const yNext = Date.UTC(y + 1, 0, 1);
  return y + (t.getTime() - yStart) / (yNext - yStart);
}

function pctOfWR(entry) {
  // Only compare canonical (rank-1) section entries — Larsson groups
  // indoor / altitude / oversized-track marks into separate sub-lists
  // that share the same event_slug. Comparing those against the
  // canonical (e.g. outdoor) WR would be apples-to-oranges, so skip them.
  if (!entry.is_main) return null;
  const wr = WR_VALUES[entry.event_slug];
  if (wr == null || entry.mark_value == null) return null;
  return EVENT_DESCENDING[entry.event_slug]
    ? (entry.mark_value / wr) * 100
    : (wr / entry.mark_value) * 100;
}

function getXVal(entry) {
  if (state.xAxis === "age") return ageAt(DOB, entry.date);
  return fracYear(entry.date);
}

function escHtml(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;",
  }[c]));
}

// `used` is rebuilt on each render; tooltip + click handlers close over it.
let _used = [];

function destroyChart() {
  if (_uplot) { _uplot.destroy(); _uplot = null; }
  _container.innerHTML = "";
}

// Always anchor the % of WR axis at 100 so marks read against the world
// record even when the athlete never reached it. A (non-legal) mark above
// 100 extends the axis so its dot stays visible; tick labels still cap at
// 100 (see the y-axis splits). Never narrower than 2 points, or the
// one-decimal labels repeat ("99.9% 99.9% 99.9%").
function pctOfWRRange(u, dMin, dMax) {
  if (dMin == null || dMax == null) return [dMin, dMax];
  const hi = Math.max(dMax, 100);
  const lo = Math.min(dMin, hi - 2);
  return [lo - (hi - lo) * 0.05, hi];
}

function renderChart() {
  destroyChart();
  const yMode = state.mode === "all" ? "pct_wr" : state.yMode;
  let family = null;
  _used = [];

  if (state.mode === "all") {
    for (const e of ENTRIES) {
      if (!(e.event_slug in WR_VALUES)) continue;
      const x = getXVal(e), y = pctOfWR(e);
      if (x == null || y == null) continue;
      _used.push({ x, y, e });
    }
  } else {
    const slug = state.eventSlug;
    if (!slug) return;
    family = EVENT_FAMILY[slug] || "track_time";
    const filt = ENTRIES.filter(e => e.event_slug === slug);
    for (const e of filt) {
      const x = getXVal(e);
      if (e.mark_value == null) continue;
      const y = yMode === "pct_wr" ? pctOfWR(e) : e.mark_value;
      if (x == null || y == null) continue;
      _used.push({ x, y, e });
    }
  }

  if (!_used.length) {
    _container.innerHTML = '<p class="chart-note">No data to display.</p>';
    return;
  }

  _used.sort((a, b) => a.x - b.x);
  const xs = _used.map(u => u.x);

  const colors = AthHelpers.themeColors();
  const series = [{}];
  const data = [xs];

  if (state.mode === "all") {
    const eventColors = {}, eventLabels = {};
    let ci = 0;
    for (const u of _used) {
      const s = u.e.event_slug;
      if (!(s in eventColors)) {
        eventColors[s] = PALETTE[ci++ % PALETTE.length];
        eventLabels[s] = u.e.event_label;
      }
    }
    for (const slug of Object.keys(eventColors)) {
      const c = eventColors[slug];
      data.push(_used.map(u => u.e.event_slug === slug ? u.y : null));
      series.push({
        label: eventLabels[slug],
        stroke: c, fill: c,
        paths: () => null,
        points: { show: true, size: 7, fill: c, stroke: c },
      });
    }
  } else {
    const c = colors.accent;
    data.push(_used.map(u => u.y));
    series.push({
      label: yMode === "pct_wr" ? "% of WR" : "Mark",
      stroke: c, fill: c,
      paths: () => null,
      points: { show: true, size: 7, fill: c, stroke: c },
    });
  }

  const fmtY = (v) => yMode === "pct_wr" ? v.toFixed(1) + "%" : AthHelpers.fmtMark(v, family);

  const tooltip = AthHelpers.makeTooltip((u, idx) => {
    const row = _used[idx];
    if (!row) return null;
    const e = row.e;
    const lines = [];
    if (state.mode === "all") lines.push(`<b>${escHtml(e.event_label)}</b>`);
    lines.push(`<b>${escHtml(e.mark_raw)}</b>`);
    if (e.date) lines.push(`<span class="ut-muted">${escHtml(e.date)}</span>`);
    if (e.venue) lines.push(`<span class="ut-muted">${escHtml(e.venue)}</span>`);
    if (yMode === "pct_wr") lines.push(`<span class="ut-muted">${row.y.toFixed(2)}% of WR</span>`);
    return lines.join("<br>");
  });

  const opts = {
    width: _container.clientWidth || 600,
    height: CHART_HEIGHT,
    series,
    legend: { show: state.mode === "all", live: false },
    cursor: { drag: { x: false, y: false }, points: { size: 10 } },
    scales: {
      // x is a fractional year or age: tick on whole years/ages only.
      x: AthHelpers.wholeUnitScale(AthHelpers.YEAR_UNIT),
      y: { range: yMode === "pct_wr" ? pctOfWRRange : AthHelpers.markRange },
    },
    axes: [
      {
        ...AthHelpers.wholeUnitAxis(AthHelpers.YEAR_UNIT),
        stroke: colors.muted,
        grid: { stroke: colors.border, width: 1 },
        ticks: { stroke: colors.border },
        label: state.xAxis === "age" ? "age (years)" : "",
        labelSize: state.xAxis === "age" ? 28 : 14,
      },
      {
        stroke: colors.muted,
        grid: { stroke: colors.border, width: 1 },
        ticks: { stroke: colors.border },
        label: yMode === "pct_wr" ? "% of WR" : "mark",
        labelSize: 30,
        size: 64,
        values: (u, vals) => vals.map(fmtY),
        // In % of WR mode the highest meaningful tick is always 100 — no
        // legal performance can be > 100% of the WR by definition. Cap
        // splits at 100 even when an over-100 dot is plotted (non-legal),
        // so the axis stays readable.
        splits: yMode === "pct_wr"
          ? (u, axisIdx, scaleMin, scaleMax, foundIncr) => {
              const out = [];
              const lo = Math.ceil(scaleMin / foundIncr) * foundIncr;
              for (let v = lo; v < 100 - 1e-9; v += foundIncr) out.push(v);
              out.push(100);
              return out;
            }
          : undefined,
      },
    ],
    plugins: [tooltip],
    hooks: {
      ready: [(u) => {
        u.over.style.cursor = "pointer";
        u.over.addEventListener("click", () => {
          const i = u.cursor.idx;
          if (i == null || _used[i] == null) { table.deselectRow(); return; }
          table.selectRow(_used[i].e.idx);
        });
      }],
    },
  };

  _uplot = new uPlot(opts, data, _container);
}

window.addEventListener("resize", () => {
  if (_uplot) _uplot.setSize({ width: _container.clientWidth, height: CHART_HEIGHT });
});

// % of WR exists only for main-list marks in events with a WR (see
// pctOfWR). Offering the toggle without one led to "No data to display".
// `slug` null asks about any event (the "All events" view).
function comparableToWR(slug) {
  return ENTRIES.some((e) => (slug == null || e.event_slug === slug) && pctOfWR(e) != null);
}

function updateControls() {
  const slug = state.eventSlug;
  const isAll = state.mode === "all";
  const canPct = !isAll && slug != null && comparableToWR(slug);

  const evWrap = document.getElementById("chart-event-wrap");
  evWrap.style.display = isAll ? "none" : "";

  const allBtn = document.getElementById("chart-all");
  allBtn.disabled = !isAll && !comparableToWR(null);
  allBtn.title = allBtn.disabled ? "No main-list marks to compare with world records" : "";
  allBtn.setAttribute("aria-pressed", isAll ? "true" : "false");
  allBtn.classList.toggle("btn-on", isAll);

  const ageBtn = document.getElementById("chart-xaxis");
  ageBtn.disabled = !DOB;
  ageBtn.title = DOB ? "" : "Date of birth unavailable";
  ageBtn.setAttribute("aria-pressed", state.xAxis === "age" ? "true" : "false");
  ageBtn.classList.toggle("btn-on", state.xAxis === "age");

  const wrBtn = document.getElementById("chart-ymode");
  const wrActive = isAll || state.yMode === "pct_wr";
  wrBtn.disabled = !isAll && !canPct;
  wrBtn.title = (isAll || canPct) ? ""
    : slug in WR_VALUES ? "No main-list marks to compare with the world record"
    : "No world record for this event";
  wrBtn.setAttribute("aria-pressed", wrActive ? "true" : "false");
  wrBtn.classList.toggle("btn-on", wrActive);
}

(function initChart() {
  const select = document.getElementById("chart-event");
  const eventCounts = {}, eventLabels = {};
  for (const e of ENTRIES) {
    if (EVENT_FAMILY[e.event_slug] === "relay") continue;
    eventCounts[e.event_slug] = (eventCounts[e.event_slug] || 0) + 1;
    eventLabels[e.event_slug] = e.event_label;
  }
  const slugs = Object.entries(eventCounts).sort((a, b) => b[1] - a[1]).map(([s]) => s);
  for (const s of slugs) {
    const opt = document.createElement("option");
    opt.value = s; opt.textContent = eventLabels[s];
    select.appendChild(opt);
  }
  state.eventSlug = slugs[0] || null;

  select.addEventListener("change", () => {
    state.eventSlug = select.value;
    if (!comparableToWR(state.eventSlug)) state.yMode = "mark";
    updateControls(); renderChart();
  });
  document.getElementById("chart-all").addEventListener("click", () => {
    state.mode = state.mode === "all" ? "single" : "all";
    if (state.mode === "all") state.yMode = "pct_wr";
    else state.yMode = "mark";
    updateControls(); renderChart();
  });
  document.getElementById("chart-xaxis").addEventListener("click", () => {
    state.xAxis = state.xAxis === "year" ? "age" : "year";
    updateControls(); renderChart();
  });
  document.getElementById("chart-ymode").addEventListener("click", () => {
    state.yMode = state.yMode === "mark" ? "pct_wr" : "mark";
    updateControls(); renderChart();
  });

  updateControls();
  renderChart();
})();

function escHtml(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;",
  }[c]));
}

const cmpMarkValue = (a, b) => {
  const av = a.mark_value, bv = b.mark_value;
  if (av == null && bv == null) return 0;
  if (av == null) return 1;
  if (bv == null) return -1;
  return av - bv;
};

const columns = [
  { title: "Event", field: "event_label", headerFilter: true, minWidth: 140,
    formatter: (val, row) => {
      const slug = row.event_slug;
      const label = escHtml(val || slug);
      return '<a href="' + SITE_ROOT + 'event/' + escHtml(slug) + '.html">' + label + '</a>';
    },
  },
  { title: "Mark", field: "mark_raw", width: 110, align: "right",
    sorter: cmpMarkValue, headerFilter: true },
  { title: "Wind", field: "wind", width: 80, align: "right" },
  { title: "Rank", field: "rank", width: 80, align: "right" },
  { title: "Pos", field: "position", width: 70 },
  { title: "Venue", field: "venue", headerFilter: true, minWidth: 160 },
  { title: "Date", field: "date", width: 120, headerFilter: true },
];

const $count = document.getElementById("visible-count");
const table = new LiteTable("#table", {
  columns: columns,
  pageSize: 100,
  indexField: "idx",
  initialSort: { field: "date", dir: "desc" },
  onCount: (n) => { if ($count) $count.textContent = n.toLocaleString(); },
});
table.setData(ENTRIES);
