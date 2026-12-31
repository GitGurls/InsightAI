const preview = JSON.parse($("#preview").textContent);
let wave =
  '<defs><linearGradient id="fade"><stop stop-color="#8355f7"/><stop offset=".5" stop-color="#9b8af4" stop-opacity="0"/><stop offset="1" stop-color="#5968ff"/></linearGradient></defs>';
for (let i = 0; i < 38; i++) {
  const k = i / 37;
  wave += `<path d="M -50 ${230 + k * 280} C 180 ${225 + k * 270}, 205 ${590 - k * 250}, 495 ${510 + k * 70} S 900 630, 1100 ${423 + k * 135} S 1300 ${185 + k * 420}, 1510 ${238 + k * 180}" fill="none" stroke="url(#fade)" stroke-width="1.1" opacity="${0.14 + k * 0.14}"/>`;
}
$("#waves").innerHTML = wave;
let active = "revenue";
function draw() {
  if (!preview[active]) return;
  const kpis = [
    ["revenue", "Net revenue", "wallet", "#5951ed"],
    ["orders", "Orders", "shopping-bag", "#0dae8b"],
    ["customers", "Customers", "users", "#8b5cf6"],
    ["aov", "Avg. order value", "receipt", "#3988f4"],
  ];
  $("#kpis").innerHTML = kpis
    .map(([k, t, i, color]) => {
      const val = preview[k].rows[0][0],
        y = preview[k].series.map((r) => r[1]),
        min = Math.min(...y),
        max = Math.max(...y);
      const line = y
        .map(
          (v, j) =>
            `${(j * 160) / (y.length - 1)},${33 - ((v - min) * 30) / (max - min || 1)}`,
        )
        .join(" ");
      return `<button class="card ${k === active ? "chosen" : ""}" data-k="${k}"><div class="row"><span class="badge" style="background:${color}17;color:${color}">${icon(i)}</span>${t}</div><strong>${["revenue", "aov"].includes(k) ? "£" : ""}${num(val)}</strong><svg class="spark" viewBox="0 0 160 36" preserveAspectRatio="none"><defs><linearGradient id="${k}" x1="0" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".21"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs><polygon points="0,36 ${line} 160,36" fill="url(#${k})"/><polyline points="${line}" fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round"/></svg></button>`;
    })
    .join("");
  $$("[data-k]").forEach(
    (button) =>
      (button.onclick = () => {
        active = button.dataset.k;
        draw();
      }),
  );
  $("#plotTitle").textContent = preview[active].title + " trend";
  renderPlot(
    $("#plot"),
    {
      columns: ["Month", preview[active].title],
      rows: preview[active].series.map((r) => [r[0].slice(0, 10), r[1]]),
    },
    $("#type").value,
    true,
  );
  renderPlot($("#markets"), preview.regions, "donut", true);
  icons();
}
$("#theme").onclick = () => {
  localStorage.theme = document.documentElement.classList.toggle("dark")
    ? "dark"
    : "light";
  draw();
};
$("#reset").onclick = () => {
  if ($("#type")) {
    $("#type").value = "area";
    active = "revenue";
    draw();
  }
};
if ($("#type")) $("#type").onchange = draw;
draw();
