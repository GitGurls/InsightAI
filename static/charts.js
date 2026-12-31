const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const esc = (v) =>
  String(v ?? "—").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const num = (v) =>
  typeof v === "number"
    ? v.toLocaleString("en-US", { maximumFractionDigits: 2 })
    : esc(v);
const icon = (n) => `<i data-lucide="${n}"></i>`,
  icons = () => lucide.createIcons();
const palette = [
  "#5851eb",
  "#12b894",
  "#9791ff",
  "#f5ad47",
  "#488ef4",
  "#ee6c89",
  "#95c9f7",
];
const kinds =
  "line area bar horizontal donut pie scatter heatmap histogram box waterfall treemap kpi table".split(
    " ",
  );
function renderPlot(el, b, kind = b.chart, compact = false) {
  const rows = b.rows,
    cols = b.columns,
    dark = document.documentElement.classList.contains("dark");
  Plotly.purge(el);
  el.innerHTML = "";
  if (!rows.length) {
    el.textContent = "No results for the selected filters.";
    return;
  }
  const measures = cols
    .map((c, i) => i)
    .filter(
      (i) =>
        (i || cols.length === 1) && rows.some((r) => typeof r[i] === "number"),
    );
  const m = measures[0] ?? 0,
    x = rows.map((r, i) =>
      cols.length === 1 ? i + 1 : esc(r[0]).slice(0, 55),
    ),
    y = rows.map((r) => r[m]);
  if (kind === "table" || !measures.length) {
    el.innerHTML = table(b);
    return;
  }
  if (kind === "kpi" && b.periods) {
    el.innerHTML =
      '<div class="stats compare">' +
      b.periods
        .map(
          (p, i) =>
            '<div class="number"><small>' +
            esc(p) +
            "</small>" +
            num(rows[0][i]) +
            "</div>",
        )
        .join("") +
      "</div>";
    return;
  }
  if (kind === "kpi") {
    el.innerHTML = `<div class="number">${num(rows[0][0])}<small>${esc(cols[0])} · first result</small></div>`;
    return;
  }
  const layout = {
    height: compact ? 242 : 318,
    autosize: true,
    margin: { l: 48, t: 14, b: 44, r: 22 },
    paper_bgcolor: "transparent",
    plot_bgcolor: "transparent",
    font: {
      family: "Inter, sans-serif",
      color: dark ? "#afb9d5" : "#707c93",
      size: 11,
    },
    colorway: palette,
    showlegend: false,
    xaxis: { showgrid: false, automargin: true, tickangle: 0, nticks: 7 },
    yaxis: {
      gridcolor: dark ? "#32405c" : "#edf0f6",
      zeroline: false,
      automargin: true,
      nticks: 6,
    },
    hoverlabel: {
      font: { family: "Inter" },
      bgcolor: dark ? "#29354c" : "white",
    },
    bargap: 0.34,
  };
  let trace = {
    x,
    y,
    type: "bar",
    name: esc(cols[m]),
    marker: { color: palette[0], cornerradius: 5 },
  };
  if (["line", "area", "scatter"].includes(kind))
    trace = {
      x,
      y,
      type: "scatter",
      mode: kind === "scatter" ? "markers" : "lines+markers",
      line: { width: 2.8, color: palette[0], shape: "spline", smoothing: 0.55 },
      marker: { size: kind === "scatter" ? 8 : 5 },
      fill: kind === "area" ? "tozeroy" : "none",
      fillcolor: "#6558ff16",
      name: esc(cols[m]),
    };
  if (kind === "horizontal") {
    trace = {
      x: y,
      y: x.map((v) => String(v).slice(0, 26)),
      type: "bar",
      orientation: "h",
      marker: { color: palette[0], cornerradius: 5 },
    };
    layout.yaxis.autorange = "reversed";
    layout.yaxis.type = "category";
    layout.yaxis.showgrid = false;
  }
  if (["pie", "donut", "treemap"].includes(kind)) {
    if (y.some((v) => v < 0)) {
      el.textContent = "Choose a bar chart for negative values.";
      return;
    }
    trace = {
      type: kind === "treemap" ? "treemap" : "pie",
      labels: x,
      values: y,
      parents: x.map(() => ""),
      hole: kind === "donut" ? 0.68 : 0,
      marker: { colors: palette },
      textinfo: kind === "treemap" ? "label" : "none",
      sort: false,
    };
    layout.showlegend = kind !== "treemap";
    layout.legend = { x: 1, y: 0.5 };
    layout.margin = { l: 10, r: 10, b: 14, t: 8 };
  }
  if (kind === "heatmap")
    trace = {
      x: measures.map((i) => esc(cols[i])),
      y: x,
      z: rows.map((r) => measures.map((i) => r[i])),
      type: kind,
      colorscale: "Purples",
    };
  if (kind === "histogram") trace = { x: y, type: kind };
  if (kind === "box") trace = { y, type: kind, name: esc(cols[m]) };
  if (kind === "waterfall")
    trace = {
      x,
      y,
      type: kind,
      measure: x.map(() => "relative"),
      increasing: { marker: { color: "#10b981" } },
      decreasing: { marker: { color: "#ef4444" } },
    };
  if (
    kind === "waterfall" ||
    (["line", "area", "scatter", "bar"].includes(kind) &&
      x.length > 3 &&
      typeof x[0] === "string" &&
      x[0].length > 16)
  ) {
    Object.assign(layout.xaxis, {
      tickangle: -45,
      tickmode: "array",
      tickvals: x,
      ticktext: x.map((v) => (v.length > 15 ? v.slice(0, 14) + "…" : v)),
      tickfont: { size: 9 },
    });
    layout.height = compact ? 285 : 380;
  }
  Plotly.newPlot(el, [trace], layout, {
    responsive: true,
    displaylogo: false,
    displayModeBar: compact ? false : "hover",
    modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"],
  });
}
function table(b) {
  return `<div class="scroll"><table><thead><tr>${b.columns.map((c, i) => `<th data-sort="${i}">${esc(c)} ↕</th>`).join("")}</tr></thead><tbody>${b.rows.map((r, i) => `<tr data-r="${i}">${r.map((v) => `<td>${num(v)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
document.addEventListener("click", (e) => {
  let th = e.target.closest("th[data-sort]");
  if (!th) return;
  let body = th.closest("table").tBodies[0],
    dir = th.dataset.dir === "1" ? -1 : 1;
  th.dataset.dir = dir;
  const val = (r) => r.cells[th.dataset.sort].innerText.replaceAll(",", "");
  [...body.rows]
    .sort(
      (a, b) =>
        dir *
        (!isNaN(val(a)) && !isNaN(val(b))
          ? Number(val(a)) - Number(val(b))
          : val(a).localeCompare(val(b))),
    )
    .forEach((r) => body.append(r));
});
