const id = $("#shell").dataset.id,
  guest = $("#shell").dataset.guest === "1",
  profile = JSON.parse($("#profile").textContent),
  ai = JSON.parse($("#enabled").textContent);
const api = "/api/" + id + "/",
  content = $("#content"),
  modal = $("#modal");
const pages = {
  overview: ["Overview", "layout-grid"],
  analyst: ["AI Analyst", "sparkles"],
  datasets: ["Datasets", "database"],
  dashboards: ["Dashboards", "panels-top-left"],
  anomalies: ["Anomalies", "scan-line"],
  reports: ["Reports", "files"],
  history: ["Conversation history", "history"],
};
const btn = (name, label, cl = "btn", attrs = "") =>
  `<button class="${cl}" ${attrs}>${icon(name)}${label}</button>`;
const ib = (name, title, attrs = "") =>
  btn(name, "", "icon", `title="${title}" aria-label="${title}" ${attrs}`);
let conversation = null,
  filters = {},
  page = "",
  timer,
  busy = false;
function toast(message) {
  clearTimeout(timer);
  $("#toast").textContent = message;
  $("#toast").hidden = false;
  timer = setTimeout(() => ($("#toast").hidden = true), 5000);
}
function dialog(title, html) {
  modal.innerHTML = `<div class="row mb-5"><h2 class="grow">${esc(title)}</h2>${ib("x", "Close", 'id="close"')}</div>${html}`;
  $("#close").onclick = () => modal.close();
  modal.showModal();
  icons();
}
function confirmAction(title, action) {
  dialog(
    title,
    '<p>This also removes related saved results.</p><button class="btn primary mt-4" id="confirm">Confirm removal</button>',
  );
  $("#confirm").onclick = () => {
    modal.close();
    action();
  };
}
async function request(url, data, stream = false) {
  const opts = data
    ? {
        method: "POST",
        headers: {
          "X-CSRFToken": decodeURIComponent(
            document.cookie.match(/insightai_csrftoken=([^;]+)/)?.[1] || "",
          ),
        },
        body: data,
      }
    : {};
  if (data && !(data instanceof FormData)) {
    opts.body = JSON.stringify(data);
    opts.headers["Content-Type"] = "application/json";
  }
  const res = await fetch(url, opts);
  if (res.redirected) {
    location.href = res.url;
    throw Error("Please sign in again.");
  }
  if (stream && res.ok) return res;
  const out = await res
    .json()
    .catch(() => ({ error: "Request failed. Reload and try again." }));
  if (!res.ok || out.error) throw Error(out.error || "Request failed.");
  return out;
}
window.addEventListener("unhandledrejection", (e) =>
  toast(e.reason.message || "Connection lost."),
);
const heading = (title, subtitle = "", right = "") =>
  `<div class="heading row"><div class="grow"><h1>${esc(title)}</h1><p>${esc(subtitle)}</p></div>${right}</div>`;
const empty = (title, text, link = "datasets", label = "Manage datasets") =>
  `<div class="empty card">${icon("chart-no-axes-combined")}<h2>${esc(title)}</h2><p>${esc(text)}</p><button class="btn primary" data-go="${link}">${label}</button></div>`;
$("#nav").innerHTML = Object.entries(pages)
  .map(([k, [label, i]]) => btn(i, label, "", `data-go="${k}"`))
  .join("");
const go = (p) => {
  if (location.hash === "#" + p) route();
  else location.hash = p;
};
$("#new").onclick = () => {
  conversation = null;
  go("analyst");
};
$("#menu").onclick = () => document.body.classList.toggle("open");
$("#source").onchange = (e) => {
  if (e.target.value) location.href = "?data=" + e.target.value + location.hash;
  else {
    e.target.selectedIndex = 0;
    go("datasets");
  }
};
$("#theme").onclick = () => {
  localStorage.theme = document.documentElement.classList.toggle("dark")
    ? "dark"
    : "light";
  route();
};
$("#user").onclick = () => dialog("Account", $("#account").innerHTML);
$("#bell").onclick = () =>
  dialog(
    "Notifications",
    `<p>${profile.rows ? num(profile.rows) + " records ready for analysis." : "Select a dataset to start."}</p><p class="my-4">${ai ? "Gemini enabled." : "Gemini unavailable · local analytics enabled."}</p><button class="btn" data-go="anomalies">Review anomalies</button>`,
  );
$("#search").onclick = () => {
  dialog(
    "Search workspace",
    '<input id="query" class="w-full" placeholder="Find pages, datasets and conversations"><div class="stack mt-4" id="hits"></div>',
  );
  const all = [
    ...$$("#nav button,#recent button"),
    ...$$("#source option").filter((o) => o.value),
  ];
  $("#query").oninput = () => {
    $("#hits").replaceChildren(
      ...all
        .filter((b) =>
          b.textContent.toLowerCase().includes($("#query").value.toLowerCase()),
        )
        .map((b) => {
          let a = document.createElement("button");
          a.textContent = b.textContent;
          a.onclick = () => {
            modal.close();
            if (b.tagName === "OPTION") location.href = "?data=" + b.value;
            else b.click();
          };
          return a;
        }),
    );
  };
  $("#query").oninput();
  $("#query").focus();
};
document.addEventListener("click", async (e) => {
  let el = e.target.closest("button,a");
  if (!el) return;
  let d = el.dataset;
  if (d.go || d.chat) {
    if (busy) {
      toast("Wait for the analysis to finish.");
      return;
    }
    document.body.classList.remove("open");
    modal.close();
    if (d.chat) conversation = d.chat;
    go(d.chat ? "analyst" : d.go);
  }
  if (d.remove)
    confirmAction("Remove dataset?", async () => {
      await request("/api/data/" + d.remove + "/", { delete: true });
      location.href = "/app/#datasets";
    });
});
function filterControl(refresh) {
  const label = Object.values(filters).filter(Boolean).length
    ? "Filtered"
    : "All data";
  const b = document.createElement("button");
  b.className = "btn";
  b.innerHTML = icon("sliders-horizontal") + label;
  b.onclick = () => {
    dialog(
      "Filter dataset",
      `<form id="filterForm">${profile.roles.date ? ["start", "end"].map((k) => `<p><label>${k === "start" ? "From" : "Through"}<input type="date" name="${k}" value="${esc(filters[k] || "")}"></label></p>`).join("") : ""}
  <p><label>Column<select name="column">${Object.keys(profile.columns)
    .map(
      (c) =>
        `<option ${filters.column === c ? "selected" : ""}>${esc(c)}</option>`,
    )
    .join("")}</select></label></p>
  <p><label>Equals<input name="value" value="${esc(filters.value || "")}" placeholder="Exact value, optional"></label></p>
  <button class="btn primary">Apply filters</button> <button type="button" class="btn" id="clear">Clear</button></form>`,
    );
    const apply = (f) => {
      filters = f;
      modal.close();
      refresh();
    };
    $("#clear").onclick = () => apply({});
    $("#filterForm").onsubmit = (e) => {
      e.preventDefault();
      let f = Object.fromEntries(new FormData(e.target));
      if (!f.value) delete f.column;
      apply(Object.fromEntries(Object.entries(f).filter(([, v]) => v)));
    };
  };
  return b;
}
function datasets() {
  content.innerHTML =
    heading(
      "Datasets",
      "Upload spreadsheets or take a read-only PostgreSQL snapshot.",
      guest
        ? '<a class="btn primary" href="/accounts/signup/">Create account</a>'
        : btn("plus", "Add dataset", "btn primary", 'id="upload"'),
    ) + `<div class="stack">${$("#sources").innerHTML}</div>`;
  if (!guest) $("#upload").onclick = upload;
  if (!profile.rows) {
    content.insertAdjacentHTML(
      "beforeend",
      `<div class="empty card mt-5"><h2>No active dataset</h2><p>Load your first file or try the UCI retail workbook.</p><button id="demo" class="btn">Try demo</button></div>`,
    );
    $("#demo").onclick = () => {
      const f = document.createElement("form");
      f.method = "post";
      f.action = "/demo/";
      f.append($("#account").content.querySelector("input").cloneNode());
      document.body.append(f);
      f.submit();
    };
    return;
  }
  const cols = Object.entries(profile.columns);
  content.insertAdjacentHTML(
    "beforeend",
    `<section class="card mt-6 stack"><div class="row"><h2 class="grow">${esc($("#source").selectedOptions[0].textContent)}</h2>${ib("pencil", "Rename", 'id="rename"')}</div>
 <div class="stats">${[
   ["Rows", profile.rows],
   ["Columns", cols.length],
   ["Missing cells", profile.missing],
   ["Possible duplicates", profile.duplicates],
 ]
   .map(([k, v]) => `<div><small>${k}</small><h2>${num(v)}</h2></div>`)
   .join("")}</div>
 <h3>Preview</h3>${table({ columns: cols.map(([c]) => c), rows: profile.preview.map((r) => cols.map(([c]) => r[c])) })}
 <h3>Schema & statistics</h3>${table({ columns: ["Field", "SQL name", "Type", "Missing", "Unique", "Min", "Mean", "Median", "Max", "Std dev"], rows: cols.map(([k, v]) => [v.label, k, v.kind, v.missing, v.unique, v.min, v.mean, v["50%"], v.max, v.std]) })}
 <h3>Preparation & relationships</h3>${[...profile.notes, ...profile.relationships].map((n) => `<p>${esc(n)}</p>`).join("")}</section>`,
  );
  $("#rename").onclick = () => {
    dialog(
      "Rename dataset",
      '<form id="renameForm"><input required maxlength="140"><button class="btn primary">Save</button></form>',
    );
    $("#renameForm").onsubmit = async (e) => {
      e.preventDefault();
      await request("/api/data/" + id + "/", {
        name: e.target.elements[0].value,
      });
      location.reload();
    };
  };
}
function upload(db = false) {
  dialog(
    "Add dataset",
    `<div class="row mb-4"><button class="btn ${db ? "" : "primary"}" id="sheet">CSV or Excel</button><button class="btn ${db ? "primary" : ""}" id="pg">PostgreSQL</button></div>
 <form id="ingest">${db ? ["host", "port", "dbname", "user", "password", "schema", "table"].map((k) => `<p><label>${k}<input required type="${k === "password" ? "password" : "text"}" name="${k}" value="${k === "port" ? "5432" : k === "schema" ? "public" : ""}"></label></p>`).join("") + "<small>Use a SELECT-only account on an approved host.</small>" : '<p><input name="file" type="file" required accept=".csv,.xlsx,.xls"></p><div id="fields"></div>'}
 <p id="issue"></p><button id="import" class="btn primary" ${db ? "" : "disabled"}>Import dataset</button></form>`,
  );
  $("#sheet").onclick = () => upload();
  $("#pg").onclick = () => upload(true);
  let f = $("#ingest"),
    submit = $("#import"),
    issue = $("#issue");
  if (!db)
    f.elements.file.onchange = async function inspect(e) {
      submit.disabled = true;
      issue.textContent = "Inspecting headers…";
      if (e.target.name === "file") $("#fields").innerHTML = "";
      let fd = new FormData(f);
      fd.set("inspect", "1");
      try {
        let { columns, sheets } = await request("/api/upload/", fd);
        $("#fields").innerHTML =
          (sheets.length
            ? `<p><label>Worksheet<select name="sheet">${sheets.map((s) => `<option ${fd.get("sheet") === s ? "selected" : ""}>${esc(s)}</option>`).join("")}</select></label></p>`
            : "") +
          `<details><summary>Configure column types</summary>${Object.entries(
            columns,
          )
            .map(
              ([k, v]) =>
                `<label class="row my-2"><span class="grow">${esc(v)}</span><select data-field="${k}"><option>auto</option><option>text</option><option>number</option><option>date</option></select></label>`,
            )
            .join("")}</details>`;
        if (sheets.length) f.elements.sheet.onchange = inspect;
        submit.disabled = false;
        issue.textContent = "";
      } catch (err) {
        issue.textContent = err.message;
      }
    };
  f.onsubmit = async (e) => {
    e.preventDefault();
    submit.disabled = true;
    issue.textContent = "Profiling dataset…";
    try {
      let fd = new FormData(f);
      fd.set(
        "options",
        JSON.stringify(
          Object.fromEntries(
            $$("[data-field]")
              .filter((el) => el.value !== "auto")
              .map((el) => [el.dataset.field, el.value]),
          ),
        ),
      );
      let data = await request("/api/upload/", fd);
      while (modal.open) {
        let ds = await request("/api/data/" + data.id + "/");
        if (ds.state === "ready") {
          location.href = "?data=" + data.id + "#datasets";
          return;
        }
        if (ds.state === "failed") throw Error(ds.error);
        await new Promise((done) => setTimeout(done, 1600));
      }
    } catch (err) {
      issue.textContent = err.message;
      submit.disabled = false;
    }
  };
}
function chartCard(b, compact = false) {
  const card = document.createElement("section");
  card.className = "card result";
  card.innerHTML = `<div class="row"><h3 class="grow">${esc(b.title)}</h3><select aria-label="Chart type">${kinds.map((k) => `<option ${b.chart === k ? "selected" : ""}>${k}</option>`).join("")}</select>${ib("maximize-2", "Fullscreen", "data-full")}${ib("image-down", "Download PNG", "data-png")}</div>
 <div class="plot"></div><div class="finding">${DOMPurify.sanitize(marked.parseInline(esc(b.summary)), { ALLOWED_TAGS: ["strong", "em", "code"] })} ${b.claims.length ? '<button class="ref">[evidence]</button>' : ""}</div>
 <details><summary>Supporting data · ${b.rows.length} rows</summary>${table(b)}</details>
 <details><summary>Executed SQL & method</summary><p>${esc(b.method)}</p><pre>${esc(b.query.sql)}</pre><small>Parameters ${esc(JSON.stringify(b.query.params))} · ${b.query.ms} ms</small></details>`;
  let plot = card.querySelector(".plot"),
    select = card.querySelector("select");
  select.onchange = () => {
    b.chart = select.value;
    renderPlot(plot, b, b.chart, compact);
  };
  card.querySelector("[data-full]").onclick = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else card.requestFullscreen();
  };
  card.querySelector("[data-png]").onclick = () =>
    plot.data
      ? Plotly.downloadImage(plot, {
          format: "png",
          filename: "InsightAI",
          scale: 2,
        })
      : toast("Choose a chart first.");
  if (b.claims.length)
    card.querySelector(".ref").onclick = () => {
      card.querySelector("details").open = true;
      for (let c of b.claims) {
        const td = card.querySelector('details tr[data-r="' + c.row + '"]')
          .cells[c.col];
        td.classList.add("proof");
        td.scrollIntoView({ block: "nearest" });
      }
    };
  requestAnimationFrame(() => {
    if (card.isConnected) select.onchange();
  });
  return card;
}
function suggestions(questions) {
  return `<div class="suggestions">${questions.map((q, i) => btn(["trending-up", "chart-column", "globe", "scan-line"][i % 4], esc(q), "", `data-ask="${esc(q)}"`)).join("")}</div>`;
}
function bubble(text) {
  $("#thread").insertAdjacentHTML(
    "beforeend",
    `<div class="bubble">${esc(text)}</div>`,
  );
}
function response(out, q) {
  const r = out.result,
    el = document.createElement("article");
  el.className = "stack";
  el.innerHTML = `<strong class="row violet">${icon("sparkles")}${esc(r.mode)}</strong>`;
  r.blocks.forEach((b) => el.append(chartCard(b)));
  el.insertAdjacentHTML(
    "beforeend",
    `<div class="stack"><strong>Recommended action</strong><p>${esc(r.blocks[0].action)}</p>
 <small>${esc(r.source)} · ${esc(r.range.filter(Boolean).join(" to ") || "All dates")} · ${esc(Object.keys(r.filters).length ? JSON.stringify(r.filters) : "No filters")}<br>${esc(r.blocks[0].limitation)}</small>
 <div class="row flex-wrap">${[
   ["copy", "Copy"],
   ["refresh-cw", "Regenerate"],
   ["pin", "Pin to dashboard"],
   ["download", "Download report"],
   ["thumbs-up", "Helpful"],
   ["thumbs-down", "Unhelpful"],
 ]
   .map(([n, t], i) => ib(n, t, `data-action="${i}"`))
   .join(
     "",
   )}<a class="btn" href="${api}export/${out.id}/csv/">CSV</a></div></div>${suggestions(r.questions)}`,
  );
  el.onclick = async (e) => {
    let a = e.target.closest("[data-action]")?.dataset.action;
    if (!a) return;
    if (a == 0) {
      await navigator.clipboard.writeText(
        r.blocks.map((b) => b.summary).join("\n"),
      );
      toast("Copied");
    }
    if (a == 1) ask(q);
    if (a == 2) pin(out);
    if (a == 3) exportDialog(out.id);
    if (+a >= 4) {
      await request(api + "history/" + conversation + "/", {
        id: out.id,
        useful: a == 4,
      });
      toast("Feedback saved");
    }
  };
  $("#thread").append(el);
  icons();
}
async function chat() {
  content.innerHTML = `<div class="row"><h2 class="grow">AI Analyst</h2><small>${ai ? "Gemini available" : "Gemini offline · local analytics"}</small><span id="filters"></span></div>
 <div id="thread">${conversation ? "" : `<section id="hello"><div class="gem">${icon("sparkles")}</div><h1>What would you like to know?</h1><p>Ask about ${esc($("#source").selectedOptions[0].textContent)} · ${num(profile.rows)} rows</p>${suggestions(profile.questions.slice(0, 4))}</section>`}</div>
 <form id="composer"><textarea rows="2" required maxlength="700" placeholder="Ask about your data…" aria-label="Business question"></textarea>${btn("arrow-up", "", "btn primary", 'title="Send"')}</form>`;
  $("#filters").append(
    filterControl(() => {
      chat();
    }),
  );
  $("#composer").onsubmit = (e) => {
    e.preventDefault();
    ask($("#composer textarea").value);
  };
  $("#composer textarea").onkeydown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      $("#composer").requestSubmit();
    }
  };
  if (conversation) {
    let res = await request(api + "history/" + conversation + "/"),
      q;
    for (let m of res.messages) {
      if (m.role === "user") {
        q = m.text;
        bubble(q);
      } else response(m, q);
    }
    $("#composer").scrollIntoView();
  }
}
async function ask(q) {
  if (busy || !q.trim()) return;
  if (/export.*pdf/i.test(q) && conversation) {
    let res = await request(api + "history/" + conversation + "/");
    const item = res.messages.filter((m) => m.result).pop();
    if (item) {
      location.href = api + "export/" + item.id + "/pdf/";
      return;
    }
  }
  busy = true;
  $("#hello")?.remove();
  $("#composer textarea").value = "";
  $("#composer button").disabled = true;
  bubble(q);
  let progress = document.createElement("div");
  progress.className = "loading";
  $("#thread").append(progress);
  progress.scrollIntoView();
  try {
    const res = await request(
        api + "ask/",
        { question: q, filters, conversation },
        true,
      ),
      stream = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    while (true) {
      let { done, value } = await stream.read();
      if (done) break;
      buffer += value;
      let lines = buffer.split("\n");
      buffer = lines.pop();
      for (let line of lines) {
        let event = JSON.parse(line);
        if (event.conversation && !conversation) {
          conversation = event.conversation;
          $("#recent").insertAdjacentHTML(
            "afterbegin",
            btn(
              "message-square",
              `<span>${esc(q)}</span>`,
              "",
              `data-chat="${conversation}"`,
            ),
          );
        }
        if (event.error) throw Error(event.error);
        if (event.progress) progress.textContent = event.progress + "…";
        if (event.finding) {
          if (progress.className === "loading") {
            progress.className = "stack";
            progress.replaceChildren();
          }
          const p = document.createElement("p");
          p.textContent = event.finding.replaceAll("**", "");
          progress.append(p);
        }
        if (event.result && page === "analyst") {
          filters = event.result.filters;
          $("#filters").replaceChildren(filterControl(chat));
          response(event, q);
          $("#thread article:last-child").scrollIntoView({ block: "start" });
        }
      }
    }
  } catch (err) {
    progress.textContent = err.message;
    progress.className = "danger";
    return;
  } finally {
    if ($("#composer button")) $("#composer button").disabled = false;
    busy = false;
  }
  progress.remove();
}
content.addEventListener("click", (e) => {
  const b = e.target.closest("[data-ask]");
  if (b) ask(b.dataset.ask);
});
async function route() {
  page = location.hash.slice(1) || "overview";
  if (!id && !["datasets", "settings"].includes(page)) page = "datasets";
  $$("aside [data-go]").forEach((b) =>
    b.classList.toggle("active", b.dataset.go === page),
  );
  content.className = page;
  content.innerHTML = '<div class="loading">Loading workspace…</div>';
  window.scrollTo(0, 0);
  try {
    if (page === "datasets") datasets();
    else if (page === "analyst") await chat();
    else if (page === "settings")
      content.innerHTML =
        heading("Settings", "Personal workspace") +
        `<section class="card stack">${$("#account").innerHTML}<small>${ai ? "Gemini enabled. Questions and schema can be sent to Google." : "Gemini offline. Local calculations are available."}</small></section>`;
    else if (page === "history") {
      content.innerHTML =
        heading("Conversation history") +
        '<div class="card stack" id="past"></div>';
      for (let el of $$("#recent button")) {
        let row = document.createElement("div");
        row.className = "row";
        row.innerHTML = el.outerHTML + ib("trash-2", "Delete conversation");
        row.lastChild.onclick = () =>
          confirmAction("Delete conversation?", async () => {
            await request(api + "history/" + el.dataset.chat + "/", {
              delete: true,
            });
            el.remove();
            conversation = null;
            route();
          });
        $("#past").append(row);
      }
      if (!$("#past").children.length)
        $("#past").innerHTML = empty(
          "No analyses yet",
          "Start with a suggested question.",
          "analyst",
          "Ask a question",
        );
    } else await workspacePage(page);
  } catch (err) {
    content.innerHTML = empty("Unable to load", err.message);
  }
  icons();
}
window.onhashchange = route;
window.addEventListener("load", route);

let boardId = null,
  currentBoard;
async function pin(out) {
  const { boards } = await request(api + "boards/", { action: "list" });
  dialog(
    "Pin chart",
    `<p class="mb-3">Select a chart and its destination</p><div class="stack"><select id="pinIndex">${out.result.blocks.map((b, i) => `<option value="${i}">${esc(b.title)}</option>`).join("")}</select><select id="dest">${boards.map((b) => `<option value="${b.id}">${esc(b.name)}</option>`).join("")}</select> <button class="btn primary" id="savePin">Pin chart</button></div>`,
  );
  $("#savePin").onclick = async () => {
    boardId = +$("#dest").value;
    await request(api + "boards/", {
      action: "pin",
      message: out.id,
      index: +$("#pinIndex").value,
      chart: out.result.blocks[+$("#pinIndex").value].chart,
      board: boardId,
    });
    modal.close();
    toast("Chart pinned");
  };
}
async function workspacePage(p) {
  if (p === "reports") return reports();
  if (p === "anomalies") return anomalies();
  return dashboard();
}
async function dashboard(action = "", params = {}) {
  let editing = page === "dashboards",
    cur = page;
  content.innerHTML = '<div class="loading">Calculating dashboard…</div>';
  const b = await request(api + "boards/", {
    board: editing ? boardId : null,
    action,
    ...params,
  });
  if (cur !== page) return;
  currentBoard = b;
  filters = b.filters;
  if (editing) boardId = b.id;
  const dates = profile.columns[profile.roles.date],
    period = dates
      ? (filters.start || dates.min) + " – " + (filters.end || dates.max)
      : "All records";
  content.innerHTML =
    heading(
      editing ? "Dashboards" : "Overview",
      b.source + "  ·  " + period,
      `<div class="row" id="tools">${btn("download", "Report", "btn", 'id="report"')}${btn("sparkles", "Ask analyst", "btn primary", 'data-go="analyst"')}</div>`,
    ) +
    (editing
      ? `<div class="row mb-5 flex-wrap"><select id="board">${b.boards.map((x) => `<option value="${x.id}" ${b.id === x.id ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select>${btn("plus", "New dashboard", "btn", 'id="create"')}<select id="widget">${b.choices.map((k) => `<option>${k}</option>`).join("")}</select>${btn("plus", "Add widget", "btn", 'id="add"')}</div>`
      : "") +
    '<div class="gridboard"></div><div id="story" class="card mt-5"></div><div id="signals" class="mt-5"></div>';
  $("#tools").prepend(filterControl(() => dashboard("filter", { filters })));
  $("#report").onclick = () => exportDialog(null, b.id);
  if (editing) {
    $("#board").onchange = (e) => {
      boardId = +e.target.value;
      dashboard();
    };
    $("#add").onclick = () => dashboard("add", { kind: $("#widget").value });
    $("#create").onclick = () => {
      dialog(
        "New dashboard",
        '<form id="createForm"><p><input required placeholder="Dashboard name"></p><button class="btn primary">Save</button></form>',
      );
      $("#createForm").onsubmit = (e) => {
        e.preventDefault();
        modal.close();
        dashboard("create", { name: e.target.elements[0].value });
      };
    };
  }
  const grid = $(".gridboard");
  b.blocks.forEach((item, i) => {
    let el = document.createElement("section");
    el.className = "card smallcard";
    if (item.error)
      el.innerHTML = `<strong>${esc(item.key)}</strong><small>${esc(item.error)}</small>`;
    else if (item.chart === "kpi" && !item.periods) {
      const value = item.rows[0]?.[0],
        unit =
          ["revenue", "aov"].includes(item.key) && profile.currency === "GBP"
            ? "£"
            : "";
      el.innerHTML = `<div class="row"><span class="badge">${icon({ orders: "shopping-bag", customers: "users", aov: "wallet", growth: "trending-up" }[item.key] || "chart-column")}</span>${esc(item.title)}</div><div class="number">${unit}${num(value)}${item.key === "growth" ? "%" : ""}</div><details><summary>Evidence</summary>${table(item)}<p>${esc(item.method)}</p><pre>${esc(item.query.sql)} ${esc(JSON.stringify(item.query.params))}</pre></details>`;
    } else {
      el = chartCard(item, true);
      el.classList.add("wide");
    }
    el.dataset.widget = item.widget;
    grid.append(el);
    if (editing) {
      const tools = document.createElement("div");
      tools.className = "row";
      tools.innerHTML =
        (i ? ib("arrow-left", "Move earlier", 'data-dir="-1"') : "") +
        (i < b.blocks.length - 1
          ? ib("arrow-right", "Move later", 'data-dir="1"')
          : "") +
        ib("x", "Remove widget", "data-delete");
      tools.onclick = async (e) => {
        let t = e.target.closest("button");
        if (!t) return;
        if (t.hasAttribute("data-delete"))
          return confirmAction("Remove widget?", () =>
            dashboard("remove", { widget: item.widget }),
          );
        let other =
          +t.dataset.dir === 1
            ? el.nextElementSibling
            : el.previousElementSibling;
        if (other) {
          if (+t.dataset.dir === 1) other.after(el);
          else other.before(el);
          await request(api + "boards/", {
            board: b.id,
            action: "layout",
            order: $$("[data-widget]").map((e) => +e.dataset.widget),
          });
          toast("Layout saved");
          dashboard();
        }
      };
      el.prepend(tools);
    }
  });
  $("#story").innerHTML =
    `<h3 class="row violet">${icon("sparkles")}${b.tokens ? "Gemini assisted summary" : "Business summary"}</h3><p class="mt-3">${esc(b.summary.replaceAll("**", "") || "Add KPI widgets to display a summary.")}</p>${ai ? btn("sparkles", "Generate with Gemini", "btn mt-3", 'id="generate"') : ""}`;
  if (ai) $("#generate").onclick = () => dashboard("summary");
  icons();
  if (typeof recentAnomalies === "function") recentAnomalies();
}

async function recentAnomalies() {
  const el = $("#signals");
  if (!el || !profile.roles.revenue || !profile.roles.date) return;
  try {
    const { block: b } = await request(api + "anomalies/", { filters });
    el.innerHTML = `<section class="card"><div class="row mb-3"><h3 class="grow">Recent anomalies</h3><button data-go="anomalies" class="btn">Explore</button></div>${b.rows.length ? table({ ...b, rows: b.rows.slice(0, 4) }) : esc(b.summary)}</section>`;
  } catch (e) {
    el.textContent = e.message;
  }
}
async function anomalies(mode = profile.roles.date ? "daily" : "transactions") {
  content.innerHTML =
    heading(
      "Anomalies",
      "Explore flagged values and their expected baselines.",
      `<div class="row" id="tools"><select id="mode">${Object.entries({
        daily: "Daily revenue",
        transactions: "Transaction amounts",
        quantity: "Quantities",
        regional: "Regional sales",
        returns: "Return rate (%)",
      })
        .map(
          ([k, v]) =>
            `<option value="${k}" ${mode === k ? "selected" : ""}>${v}</option>`,
        )
        .join("")}</select></div>`,
    ) +
    '<div id="alerts" class="stack"><div class="loading">Checking patterns…</div></div>';
  $("#tools").append(filterControl(() => anomalies(mode)));
  $("#mode").onchange = (e) => anomalies(e.target.value);
  icons();
  let el = $("#alerts");
  try {
    const { block: b } = await request(api + "anomalies/", { filters, mode });
    el.replaceChildren(chartCard(b));
    el.insertAdjacentHTML(
      "beforeend",
      table(b) +
        "<p>" +
        esc(b.action) +
        "</p><small>" +
        esc(b.limitation) +
        "</small>",
    );
    icons();
  } catch (e) {
    el.textContent = e.message;
  }
}

function exportDialog(mid, board = "") {
  dialog(
    "Download report",
    `<p class="mb-4">A copy of these results will be saved in Reports.</p><div class="stack">${["pdf", "xlsx", "csv"].map((fmt) => `<a class="btn" href="${api}export/${mid || 0}/${fmt}/?board=${board}">${icon("download")} ${fmt.toUpperCase()}</a>`).join("")}</div>`,
  );
}
async function reports() {
  const data = await request(api + "reports/");
  content.innerHTML =
    heading(
      "Reports",
      "Saved exports from your conversations and dashboards.",
    ) + '<div class="stack" id="files"></div>';
  if (!data.reports.length)
    $("#files").innerHTML = empty(
      "No reports yet",
      "Download your first report from an analysis.",
      "analyst",
      "New analysis",
    );
  for (let r of data.reports) {
    let row = document.createElement("div");
    row.className = "card row";
    row.innerHTML = `${icon("file-text")}<div class="grow"><strong>${esc(r.title)}</strong><small>${esc(r.format.toUpperCase())} · ${new Date(r.created_at).toLocaleString()}</small></div><a class="btn" href="${api}reports/${r.id}/">${icon("download")}</a>${ib("trash-2", "Delete report")}`;
    row.querySelector("button").onclick = () =>
      confirmAction("Delete saved report?", async () => {
        await request(api + "reports/" + r.id + "/", { delete: true });
        reports();
      });
    $("#files").append(row);
  }
  icons();
}
