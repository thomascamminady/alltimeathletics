// Shared helpers for uPlot charts: athletics-time formatter, theme bridge,
// a tiny tooltip plugin, and axis/range helpers.
//
// Globals: window.AthHelpers = { fmtMark, themeColors, makeTooltip,
//   epochSecondsFromIsoDate, wholeUnitScale, wholeUnitAxis, markRange,
//   YEAR_UNIT, EPOCH_YEAR_UNIT }.

(function () {
  const FIELD_FAMILIES = new Set([
    "field_distance",
    "field_distance_wind",
    "combined_points",
  ]);

  // Mirrors `_format_y_tick` in src/alltimeathletics/site.py.
  function fmtMark(v, family) {
    if (v == null || !Number.isFinite(v)) return "";
    if (family && FIELD_FAMILIES.has(family))
      return v.toFixed(2).replace(/\.?0+$/, "");
    if (v < 60) return v.toFixed(2);
    if (v < 3600) {
      const m = Math.floor(v / 60), s = v - m * 60;
      return `${m}:${s < 10 ? "0" : ""}${s.toFixed(2)}`;
    }
    const h = Math.floor(v / 3600);
    const rem = v - h * 3600;
    const m = Math.floor(rem / 60);
    const s = Math.round(rem - m * 60);
    return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  // Read theme colors from CSS custom properties so charts honor light/dark.
  function themeColors() {
    const cs = getComputedStyle(document.documentElement);
    const get = (k, fallback) => (cs.getPropertyValue(k).trim() || fallback);
    return {
      fg: get("--fg", "#222"),
      muted: get("--fg-muted", "#666"),
      border: get("--border", "#ddd"),
      accent: get("--accent", "#0a58ca"),
      bg: get("--bg", "#fff"),
    };
  }

  function epochSecondsFromIsoDate(s) {
    if (!s) return null;
    const t = Date.parse(s);
    return Number.isFinite(t) ? Math.floor(t / 1000) : null;
  }

  // Tooltip plugin. `getText(u, dataIdx) -> string|null` returns innerHTML
  // (caller must escape). Returning null hides the tooltip for that point.
  function makeTooltip(getText) {
    let el = null;
    return {
      hooks: {
        init: (u) => {
          el = document.createElement("div");
          el.className = "uplot-tooltip";
          el.style.display = "none";
          u.over.appendChild(el);
        },
        setCursor: (u) => {
          if (!el) return;
          const { idx, left, top } = u.cursor;
          if (idx == null || idx < 0 || left < 0 || top < 0) {
            el.style.display = "none";
            return;
          }
          const text = getText(u, idx);
          if (!text) {
            el.style.display = "none";
            return;
          }
          el.innerHTML = text;
          el.style.display = "";
          // Position to the right of the cursor by default; flip if it would
          // overflow the plot area on the right.
          const pad = 12;
          const rect = u.over.getBoundingClientRect();
          let x = left + pad;
          if (x + el.offsetWidth > rect.width) x = left - pad - el.offsetWidth;
          let y = top - el.offsetHeight - 6;
          if (y < 0) y = top + 14;
          el.style.transform = `translate(${x}px, ${y}px)`;
        },
        destroy: () => {
          if (el && el.parentNode) el.parentNode.removeChild(el);
          el = null;
        },
      },
    };
  }

  // ---- Axes labelled in whole units (years, ages) -------------------------
  //
  // Left to its defaults, uPlot treats x as *time*, pads a lone point by
  // ~1000 days' worth of seconds (labels like "5094000"), and on spans of a
  // few units picks half-unit ticks that whole-number labels print twice
  // ("2018 2018 2019 2019"). These helpers tick only on whole units, 1, 2,
  // 5, 10, ... apart, and always keep at least `minSpan` units in view.
  //
  // A "unit" converts between the chart's x values and the labelled unit:
  // YEAR_UNIT for x already in (fractional) years or ages, EPOCH_YEAR_UNIT
  // for x in epoch seconds labelled by calendar year.
  const WHOLE_STEPS = [1, 2, 5, 10, 20, 25, 50, 100, 200];

  const YEAR_UNIT = {
    toUnit: (v) => v,
    fromUnit: (k) => k,
    unitSize: 1,
  };

  const EPOCH_YEAR_UNIT = {
    toUnit: (sec) => {
      const y = new Date(sec * 1000).getUTCFullYear();
      const start = Date.UTC(y, 0, 1) / 1000;
      const next = Date.UTC(y + 1, 0, 1) / 1000;
      return y + (sec - start) / (next - start);
    },
    // Date.UTC maps years 0-99 to 19xx; every year here is far past that.
    fromUnit: (year) => Date.UTC(year, 0, 1) / 1000,
    unitSize: 365.2425 * 86400,
  };

  function wholeUnitScale(unit, { minSpan = 2, pad = 0.15 } = {}) {
    return {
      time: false,
      range: (u, min, max) => {
        // For a single x value uPlot has already widened (min, max) by its
        // magnitude (2026 -> [0, 4100]) before calling us, so take the extent
        // from the x data itself; uPlot requires it sorted ascending.
        const xs = u.data && u.data[0];
        if (xs && xs.length) {
          min = xs[0];
          max = xs[xs.length - 1];
        }
        if (min == null || max == null) return [min, max];
        let lo = Math.floor(unit.toUnit(min) - pad);
        let hi = Math.ceil(unit.toUnit(max) + pad);
        if (hi - lo < minSpan) {
          const extra = minSpan - (hi - lo);
          lo -= Math.floor(extra / 2);
          hi += Math.ceil(extra / 2);
        }
        return [unit.fromUnit(lo), unit.fromUnit(hi)];
      },
    };
  }

  function wholeUnitAxis(unit) {
    return {
      incrs: WHOLE_STEPS.map((n) => n * unit.unitSize),
      splits: (u, axisIdx, scaleMin, scaleMax, foundIncr) => {
        const step = Math.max(1, Math.round(foundIncr / unit.unitSize));
        const out = [];
        let k = Math.ceil(unit.toUnit(scaleMin) / step - 1e-9) * step;
        for (let v = unit.fromUnit(k); v <= scaleMax; v = unit.fromUnit((k += step))) {
          out.push(v);
        }
        return out;
      },
      values: (u, vals) => vals.map((v) => String(Math.round(unit.toUnit(v)))),
    };
  }

  // y range for marks that never collapses. uPlot pads a single value by
  // its order of magnitude (a lone 2:05:00 marathon got a 0-4:00:00 axis),
  // and on a very tight spread (2.31 vs 2.32) it picks ticks finer than
  // fmtMark prints, so labels repeat ("2.31 2.31 2.31"). Keep at least ten
  // label steps in view: hundredths, or whole seconds from an hour up.
  function markRange(u, dMin, dMax) {
    if (dMin == null || dMax == null) return [dMin, dMax];
    const step = Math.max(Math.abs(dMin), Math.abs(dMax)) >= 3600 ? 1 : 0.01;
    if (dMax - dMin < 1e-9) {
      const pad = Math.max(Math.abs(dMin) * 0.02, 5 * step);
      return [dMin - pad, dMax + pad];
    }
    const mid = (dMin + dMax) / 2;
    return uPlot.rangeNum(Math.min(dMin, mid - 5 * step), Math.max(dMax, mid + 5 * step), 0.1, true);
  }

  window.AthHelpers = {
    fmtMark,
    themeColors,
    makeTooltip,
    epochSecondsFromIsoDate,
    wholeUnitScale,
    wholeUnitAxis,
    markRange,
    YEAR_UNIT,
    EPOCH_YEAR_UNIT,
  };
})();
