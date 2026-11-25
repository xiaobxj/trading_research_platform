"use strict";
const $ = (sel, ctx = document) => ctx.querySelector(sel);
const main = $("#content"),
  dialog = $("#dialog"),
  dialogBody = $("#dialog-body");
const data = {
  datasets: [],
  runs: [],
  tasks: [],
  skills: [],
  workers: [],
  strategies: [],
  catalog: {},
};
const navSections = [
  [
    "研究空间",
    [
      ["overview", "工作台总览", "home"],
      ["tasks", "研究任务", "agent"],
      ["runs", "回测实验", "chart"],
      ["maintenance", "工作台维护", "code"],
    ],
  ],
  [
    "模块管理",
    [
      ["data", "行情数据库", "db"],
      ["strategies", "策略开发", "code"],
      ["skills", "Skill Hub", "book"],
      ["workers", "Worker 管理", "cpu"],
    ],
  ],
];
const paths = {
  home: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  agent:
    "M6 7h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z M12 4v3 M8 12h.01 M16 12h.01 M9 16h6 M1 11v4 M23 11v4",
  chart: "M3 3v17h18 M6 14l4-4 4 2 6-7",
  db: "M4 6c0-4 16-4 16 0s-16 4-16 0z M4 6v6c0 4 16 4 16 0V6 M4 12v6c0 4 16 4 16 0v-6",
  code: "M8 7l-5 5 5 5 M16 7l5 5-5 5 M14 4l-4 16",
  book: "M4 4h6c1 0 2 1 2 2v14c0-2-2-3-4-3H3V5a1 1 0 0 1 1-1z M12 6c0-1 1-2 2-2h6a1 1 0 0 1 1 1v12h-5c-2 0-4 1-4 3",
  cpu: "M6 6h12v12H6z M9 2v4 M15 2v4 M9 18v4 M15 18v4 M2 9h4 M2 15h4 M18 9h4 M18 15h4 M10 10h4v4h-4z",
  plus: "M12 5v14 M5 12h14",
  arrow: "M4 12h15 M13 6l6 6-6 6",
  folder: "M3 7V5h7l2 3h9v11H3z",
  down: "M12 3v12 M7 10l5 5 5-5 M4 15v5h16v-5",
  layers: "M3 8l9-5 9 5-9 5z M3 12l9 5 9-5 M3 16l9 5 9-5",
  play: "M7 4l13 8-13 8z",
  compare: "M3 7h16 M15 3l4 4-4 4 M21 17H5 M9 13l-4 4 4 4",
  clock: "M12 3a9 9 0 1 1-.01 0 M12 7v6l4 2",
};
function icon(key) {
  return `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[key] || paths.folder}"></path></svg>`;
}
function h(s) {
  return String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
}
function n(v, places = 0) {
  return v !== null && v !== undefined && Number.isFinite(Number(v))
    ? Number(v).toLocaleString("zh-CN", { maximumFractionDigits: places })
    : "—";
}
function pct(v, signed = false) {
  return v == null ? "—" : `${signed && v > 0 ? "+" : ""}${n(v, 2)}%`;
}
function renderDate(v) {
  if (!v) return "—";
  const value = String(v);
  if (!/(?:Z|[+-]\d\d:\d\d)$/.test(value))
    return value.replace("T", " ").slice(0, 16);
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("sv-SE", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
function rowId(x, id) {
  return x.find((o) => o.id === id);
}
function route() {
  return location.hash.slice(1).split("/").map(decodeURIComponent);
}
function go(page, id) {
  location.hash = page + (id ? "/" + encodeURIComponent(id) : "");
}
function btn(title, action, id = "", kind = "", symbol = "") {
  return `<button type="button" class="btn ${kind}" data-act="${h(action)}" data-id="${h(id)}">${symbol ? icon(symbol) : ""}${h(title)}</button>`;
}
function head(title, actions = "", trail = "") {
  return `<header class="pagehead"><div><div class="crumb">${icon("folder")} 研究工作区${trail ? " / " + h(trail) : ""}</div><h1>${h(title)}</h1></div><div class="actions">${actions}</div></header>`;
}
function stat(label, value, symbol) {
  return `<div class="stat"><span>${h(label)}</span><b>${h(value)}</b>${icon(symbol)}</div>`;
}
function tag(text, kind = "") {
  return `<span class="tag ${kind}">${h(text)}</span>`;
}
function empty(text, action = "") {
  return `<div class="empty">${h(text)}${action ? "<div>" + action + "</div>" : ""}</div>`;
}
function table(headers, rows, emptyText) {
  return rows.length
    ? `<div class="tablewrap"><table><thead><tr>${headers.map((x) => `<th scope="col">${h(x)}</th>`).join("")}</tr></thead><tbody>${rows.map((c) => `<tr>${c.map((x) => `<td>${x}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
    : empty(emptyText);
}
function panel(title, body, action = "") {
  return `<section class="panel"><div class="panelhead"><h2>${h(title)}</h2>${action}</div>${body}</section>`;
}
function info(entries) {
  return `<dl class="info-list">${entries.map(([k, v]) => `<div><dt>${h(k)}</dt><dd>${v}</dd></div>`).join("")}</dl>`;
}
function optionList(items, selected, label) {
  return items
    .map(
      (x) =>
        `<option value="${h(x.id)}" ${x.id === selected ? "selected" : ""}>${h(label ? label(x) : x.name || x.id)}</option>`,
    )
    .join("");
}
function linked(page, id, label) {
  return `<a href="#${page}/${encodeURIComponent(id)}">${h(label || id)}</a>`;
}
function status(key) {
  return tag(
    {
      queued: "等待执行",
      running: "运行中",
      completed: "已完成",
      succeeded: "已完成",
      failed: "失败",
      cancelled: "已取消",
      cancelling: "正在取消",
      canceled: "已取消",
      interrupted: "已中断",
      stopped: "已停止",
      done: "已完成",
    }[key] || key,
    key === "failed" ? "error" : isActive(key) ? "warn" : "",
  );
}
function isActive(key) {
  return ["running", "queued", "cancelling", "pending"].includes(key);
}
let paint = 0,
  online = false,
  toastTimer,
  refreshing = false,
  lastRun = null,
  catalogQuery = "",
  catalogPeriod = "",
  catalogOffset = 0,
  fillOffset = 0,
  fillKey = "",
  inFlight = false;
const cache = new Map(),
  charts = new Map();
async function api(path, body) {
  const opt =
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        };
  const response = await fetch("/api/" + path, { cache: "no-store", ...opt });
  let obj;
  try {
    obj = await response.json();
  } catch {
    throw Error(`服务器返回 HTTP ${response.status}`);
  }
  if (!response.ok || obj.error)
    throw Error(
      typeof obj.error === "string" ? obj.error : obj.detail || "服务请求失败",
    );
  return obj;
}
function toast(msg, fail = false) {
  let el = $("#toast");
  el.className = "toast" + (fail ? " fail" : "");
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), fail ? 8500 : 3200);
}
function connection(ok) {
  online = ok;
  let el = $("#connection");
  el.className = "connection " + (ok ? "up" : "down");
  el.innerHTML = `<i></i>${ok ? "本地服务在线" : "连接中断"}`;
}
async function state() {
  const next = await api("state");
  Object.assign(data, next);
  connection(true);
}
async function getRun(id) {
  if (!cache.has(id)) {
    const item = await api("runs/" + encodeURIComponent(id));
    cache.set(id, item);
    if (cache.size > 5) cache.delete(cache.keys().next().value);
  }
  return cache.get(id);
}
function nav(page) {
  $("#navigation").innerHTML = navSections
    .map(
      ([label, items]) =>
        `<div class="navgroup">${label}</div>${items.map(([id, name, key]) => `<a href="#${id}" class="navitem ${page === id ? "active" : ""}" ${page === id ? 'aria-current="page"' : ""}>${icon(key)}${name}</a>`).join("")}`,
    )
    .join("");
}
function runTable(runs) {
  return table(
    ["实验名称", "来源", "总收益率", "最大回撤", "成交笔数", "创建时间"],
    runs.map((r) => [
      `<span class="primarycell">${linked("runs", r.id, r.name)}</span><small class="muteline mono">${h(r.id)}</small>`,
      tag(r.task_id ? "Worker" : "手动"),
      `<span class="num ${r.metrics.return_pct >= 0 ? "positive" : "negative"}">${pct(r.metrics.return_pct, true)}</span>`,
      `<span class="num">${pct(r.metrics.max_drawdown_pct)}</span>`,
      `<span class="num">${n(r.metrics.trades)}</span>`,
      `<span class="num">${h(renderDate(r.created_at))}</span>`,
    ]),
    "尚无回测，导入 K 线后即可运行基线策略。",
  );
}
function taskTable(items) {
  return table(
    ["研究目标", "Worker", "状态", "创建时间"],
    items.map((t) => [
      linked("tasks", t.id, t.goal),
      h(t.worker_id || "—"),
      status(t.status),
      h(renderDate(t.created_at)),
    ]),
    "尚无研究任务。可从任一回测报告创建任务。",
  );
}
function seriesFrom(run) {
  const initial = Number(run.capital || run.equity?.[0]?.equity);
  if (!initial) return [];
  return (run.equity || [])
    .map((p) => [
      Date.parse(String(p.time).replace(" ", "T")),
      100 * (p.equity / initial - 1),
    ])
    .filter((p) => p.every(Number.isFinite));
}
const colors = ["#d8ee90", "#93d5dc"];
function chart(runs, title = "累计收益曲线") {
  const id = "plot-" + charts.size;
  const lines = runs.filter(Boolean).map((r, i) => ({
    name: r.name || r.id,
    values: seriesFrom(r),
    color: colors[i],
    id: r.id,
  }));
  charts.set(id, lines);
  return `<section class="chart-card"><div class="panelhead"><h2>${h(title)}</h2>${tag("累计收益率 · %")}</div><div class="plot" id="${id}" aria-label="${h(title)}"></div><div class="chart-foot">${lines.map((l) => `<span class="legend"><i style="background:${l.color}"></i>${h(l.name)}</span>`).join("")}</div></section>`;
}
function plotAll() {
  for (const [id, lines] of charts) {
    const host = document.getElementById(id);
    if (!host) continue;
    const active = lines.filter((l) => l.values.length);
    if (!active.length) {
      host.innerHTML = empty("运行第一次回测后，曲线会显示在这里。");
      continue;
    }
    const width = Math.max(host.clientWidth, 220),
      height = Math.max(host.clientHeight, 140),
      left = 47,
      right = 12,
      top = 12,
      bottom = 23;
    let minX = Infinity,
      maxX = -Infinity,
      minY = 0,
      maxY = 0;
    active.forEach((line) =>
      line.values.forEach(([x, y]) => {
        minX = Math.min(minX, x);
        maxX = Math.max(maxX, x);
        minY = Math.min(minY, y);
        maxY = Math.max(maxY, y);
      }),
    );
    if (minX === maxX) maxX++;
    if (minY === maxY) {
      minY -= 0.5;
      maxY += 0.5;
    }
    const pad = (maxY - minY) * 0.05;
    maxY += pad;
    minY -= pad;
    const x = (t) =>
        left + ((t - minX) / (maxX - minX)) * (width - left - right),
      y = (v) => top + ((maxY - v) / (maxY - minY)) * (height - top - bottom);
    const label = (tx, ty, s, anchor = "start") =>
      `<text x="${tx}" y="${ty}" text-anchor="${anchor}" fill="#becdbf" font-family="monospace" font-size="10">${s}</text>`;
    let grid = "";
    for (let i = 0; i < 5; i++) {
      const val = maxY - ((maxY - minY) * i) / 4,
        py = y(val);
      grid +=
        `<path stroke="#466154" stroke-dasharray="2 4" d="M${left} ${py}H${width - right}"/>` +
        label(left - 6, py + 3, n(val, 1), "end");
    }
    const ticks = width < 430 ? 3 : 5;
    for (let i = 0; i < ticks; i++) {
      const t = minX + (i * (maxX - minX)) / (ticks - 1),
        d = new Date(t),
        date = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
      grid += label(
        x(t),
        height - 3,
        date,
        i === 0 ? "start" : i === ticks - 1 ? "end" : "middle",
      );
    }
    const paths = active
      .map((line) => {
        const values = line.values;
        const stride = Math.max(1, Math.ceil(values.length / (width * 1.2))),
          points = [];
        for (let i = 0; i < values.length; i += stride) {
          const bucket = values.slice(i, i + stride);
          let low = bucket[0],
            high = bucket[0];
          for (const p of bucket) {
            if (p[1] < low[1]) low = p;
            if (p[1] > high[1]) high = p;
          }
          points.push(...[low, high].sort((a, b) => a[0] - b[0]));
        }
        points.unshift(values[0]);
        points.push(values[values.length - 1]);
        const d = points
          .map(
            (p, i) =>
              (i ? "L" : "M") + x(p[0]).toFixed(1) + " " + y(p[1]).toFixed(1),
          )
          .join("");
        return `<path d="${d}" fill="none" stroke="${line.color}" stroke-width="1.8" stroke-linejoin="round"/>`;
      })
      .join("");
    host.innerHTML = `<svg role="img" aria-label="累计收益率随时间变化" viewBox="0 0 ${width} ${height}">${grid}${paths}</svg><span class="tip" hidden></span>`;
    const tip = $(".tip", host);
    host.onpointerleave = () => (tip.hidden = true);
    host.onpointermove = (e) => {
      const px = e.clientX - host.getBoundingClientRect().left;
      const t = minX + ((px - left) / (width - left - right)) * (maxX - minX);
      let texts = [];
      for (const line of active) {
        const a = line.values;
        if (t < a[0][0] || t > a[a.length - 1][0]) continue;
        let lo = 0,
          hi = a.length - 1;
        while (lo < hi) {
          const m = Math.ceil((lo + hi) / 2);
          if (a[m][0] <= t) lo = m;
          else hi = m - 1;
        }
        texts.push(line.name + " " + pct(a[lo][1], true));
      }
      if (!texts.length) {
        tip.hidden = true;
        return;
      }
      tip.textContent =
        new Date(t).toLocaleDateString("zh-CN") + " · " + texts.join(" / ");
      tip.hidden = false;
      tip.style.left =
        Math.max(0, Math.min(width - tip.offsetWidth, px + 10)) + "px";
      tip.style.top = "0";
    };
  }
}
function overview(run) {
  const ds = rowId(data.datasets, run?.dataset_id) || data.datasets[0];
  const acts =
    btn("新建回测", "new-run", "", "", "play") +
    btn("研究任务", "new-task", "", "primary", "plus");
  const summary = ds
    ? info([
        ["数据集", h(ds.name)],
        [
          "覆盖区间",
          `${h(ds.start?.slice(0, 10))} ～ ${h(ds.end?.slice(0, 10))}`,
        ],
        ["行情记录", n(ds.rows)],
        ["周期", h(ds.period)],
        [
          "版本",
          `<span class="mono" title="${h(ds.id)}">${h(ds.id?.slice(0, 12))}…</span>`,
        ],
      ])
    : empty("先导入本地行情文件。", btn("导入数据", "import", "", "", "down"));
  return (
    head("研究总览", acts) +
    `<section class="stats">${stat("数据集版本", n(data.datasets.length), "db")}${stat("回测实验", n(data.runs.length), "chart")}${stat("运行中任务", n(data.tasks.filter((t) => isActive(t.status)).length), "agent")}${stat("可用技能", n(data.skills.length), "book")}</section><div class="grid">${chart(run ? [run] : [], "最近实验表现")}${panel("研究数据", summary, btn("查看", "to-data", "", "quiet", "arrow"))}</div>` +
    panel(
      "最近回测",
      runTable(data.runs.slice(0, 5)),
      btn("全部实验", "to-runs", "", "quiet", "arrow"),
    ) +
    panel(
      "研究任务",
      taskTable(data.tasks.slice(0, 3)),
      btn("全部任务", "to-tasks", "", "quiet", "arrow"),
    )
  );
}
function runsPage() {
  return (
    head(
      "回测实验",
      btn("比较实验", "compare", "", "", "compare") +
        btn("新建回测", "new-run", "", "primary", "plus"),
    ) +
    panel("实验记录", runTable(data.runs), tag(n(data.runs.length) + " 次运行"))
  );
}
function runPage(r) {
  const m = r.metrics,
    orders = r.orders || [],
    fills = r.fills || [];
  if (fillKey !== r.id) {
    fillOffset = 0;
    fillKey = r.id;
  }
  lastRun = r;
  const pageSize = 40;
  const rows = fills
    .slice(fillOffset, fillOffset + pageSize)
    .map((f) => [
      h(f.time),
      h(f.symbol),
      h(f.qty),
      n(f.price, 5),
      n(f.fee, 4),
      h(
        { roll_close: "换月平仓", roll_open: "换月开仓", signal: "策略信号" }[
          f.reason
        ] || f.reason,
      ),
    ]);
  return (
    head(
      r.name,
      `<a class="btn" download href="/api/runs/${encodeURIComponent(r.id)}/export">${icon("down")}导出实验</a>` +
        btn("比较实验", "compare", r.id, "", "compare") +
        btn("从此实验研究", "new-task", r.id, "primary", "plus"),
      "回测实验",
    ) +
    `<section class="stats">${stat("总收益率", pct(m.return_pct, true), "chart")}${stat("最大回撤", pct(m.max_drawdown_pct), "down")}${stat("成交笔数", n(m.trades), "layers")}${stat("期末权益", n(m.end_equity, 2), "db")}</section><div class="grid">${chart([r])}${panel(
      "运行配置",
      info([
        ["运行编号", h(r.id)],
        ["策略", h(r.strategy_id)],
        [
          "数据集",
          linked("data", r.dataset_id, r.dataset_name || r.dataset_id),
        ],
        ["初始资金", n(r.capital, 2)],
        ["手续费 / 手", n(r.fee, 3)],
        ["滑点 / 跳", n(r.slippage, 3)],
        [
          "关联任务",
          r.task_id ? linked("tasks", r.task_id, "查看研究记录") : "手动运行",
        ],
      ]),
    )}</div>` +
    panel(
      "成交明细",
      table(
        ["时间", "合约", "数量（带方向）", "成交价", "手续费", "原因"],
        rows,
        "本次运行没有成交。",
      ) +
        (fills.length > pageSize
          ? `<div class="actions pager">${btn("上一页", "prev-fills", "", "slim")}<small>${fillOffset + 1} – ${Math.min(fillOffset + pageSize, fills.length)} / ${fills.length}</small>${btn("下一页", "next-fills", "", "slim")}</div>`
          : ""),
    ) +
    panel(
      "策略快照",
      `<details><summary>查看参数与策略源码</summary><pre class="code">${h(JSON.stringify(r.params, null, 2))}\n\n${h(r.code)}</pre></details>` +
        (orders.length
          ? `<details class="sectiongap"><summary>查看信号记录（${orders.length}）</summary>${table(
              ["信号时间", "合约", "目标仓位"],
              orders
                .slice(0, 100)
                .map((o) => [h(o.signal_bar), h(o.symbol), h(o.target)]),
              "",
            )}<small class="subtle">显示前 ${Math.min(orders.length, 100)} 条</small></details>`
          : ""),
    )
  );
}
function comparePage(a, b) {
  if (!a || !b)
    return (
      head("比较实验", btn("选择实验", "compare", "", "primary", "compare")) +
      empty("请选择两次回测。")
    );
  const metricRows = [
    [
      "累计收益率",
      pct(a.metrics.return_pct, true),
      pct(b.metrics.return_pct, true),
    ],
    [
      "最大回撤",
      pct(a.metrics.max_drawdown_pct),
      pct(b.metrics.max_drawdown_pct),
    ],
    ["成交笔数", n(a.metrics.trades), n(b.metrics.trades)],
    ["总交易成本", n(a.metrics.costs, 2), n(b.metrics.costs, 2)],
    ["策略", a.strategy_id, b.strategy_id],
    ["数据版本", a.dataset_id, b.dataset_id],
    ["参数", JSON.stringify(a.params), JSON.stringify(b.params)],
  ];
  return (
    head("比较实验", btn("重新选择", "compare", "", "", "compare")) +
    chart([a, b], "累计收益对比") +
    `<div class="sectiongap">${panel("实验对照", table(["指标", a.name, b.name], metricRows.map((row) => row.map(h)).concat([["完整报告", linked("runs", a.id, "查看实验 A"), linked("runs", b.id, "查看实验 B")]]), ""))}</div>`
  );
}
function taskPage(t) {
  const runs = (t.runs || [])
    .map((r) => (typeof r === "string" ? rowId(data.runs, r) : r))
    .filter(Boolean);
  const baseline = rowId(data.runs, t.baseline_run_id);
  let actions = isActive(t.status)
    ? btn("取消任务", "cancel", t.id, "danger")
    : btn("继续会话", "continue", t.id, "primary", "plus");
  if (baseline && runs.length)
    actions += btn(
      "对比基线",
      "pair",
      JSON.stringify([baseline.id, runs[runs.length - 1].id]),
      "",
      "compare",
    );
  const logs = (t.events || [])
    .map(
      (e) =>
        `<li><time>${h(renderDate(e.time))}</time><span>${h(e.message)}</span></li>`,
    )
    .join("");
  return (
    head("研究任务详情", actions, "研究任务") +
    panel(
      "研究目标",
      `<h3 class="break">${h(t.goal)}</h3>${info([
        ["状态", status(t.status)],
        ["Worker", h(t.worker_id)],
        ["工作流", h(workflowName(t.workflow || t.profile?.workflow))],
        ["Codex 会话", h(t.thread_id || "尚未建立")],
        ["迭代预算", h(t.max_rounds ?? "—")],
        ["基线", baseline ? linked("runs", baseline.id, baseline.name) : "—"],
      ])}`,
    ) +
    panel(
      "执行记录",
      logs
        ? `<ol class="logs">${logs}</ol>`
        : empty("正在等待 worker 发送事件。"),
    ) +
    ((t.workflow || t.profile?.workflow) === "report" && !runs.length
      ? ""
      : panel("关联回测", runTable(runs))) +
    (t.inputs && Object.keys(t.inputs).length
      ? panel(
          "任务输入",
          `<pre class="code">${h(JSON.stringify(t.inputs, null, 2))}</pre>`,
        )
      : "") +
    ((t.artifacts || []).length
      ? panel(
          "Markdown 交付物",
          t.artifacts
            .map(
              (a, i) =>
                `<details class="sectiongap" ${i === t.artifacts.length - 1 ? "open" : ""}><summary>第 ${h(a.round)} 轮</summary><pre class="code">${h(a.content)}</pre><a class="btn slim" download="report-${h(t.id)}-${h(a.round)}.md" href="data:text/markdown;charset=utf-8,${encodeURIComponent(a.content)}">下载 Markdown</a></details>`,
            )
            .join(""),
        )
      : "") +
    (t.result
      ? panel(
          "研究结论",
          `<pre class="code">${h(typeof t.result === "string" ? t.result : JSON.stringify(t.result, null, 2))}</pre>`,
        )
      : "")
  );
}
function datasetPage(ds) {
  const quality = ds.quality || {};
  return (
    head(
      ds.name,
      btn("预览行情", "rows", ds.id, "", "layers") +
        (ds.kind === "bar"
          ? btn("用此数据回测", "new-run", ds.id, "primary", "play")
          : ""),
      "行情数据库",
    ) +
    panel(
      "数据版本",
      info([
        ["版本", h(ds.id)],
        ["行情类型", h(ds.kind)],
        ["周期", h(ds.period)],
        ["记录数", n(ds.rows)],
        ["起止时间", h(ds.start) + " ～ " + h(ds.end)],
        ["时区", h(ds.timezone)],
        ["合约乘数", n(ds.multiplier, 4)],
        ["最小变动价位", n(ds.tick_size, 6)],
        ["文件", h(ds.path)],
        ["校验值", h(ds.source_sha256)],
      ]),
    ) +
    panel(
      "导入核对",
      `<pre class="code">${h(JSON.stringify(quality, null, 2))}</pre>`,
    )
  );
}
function dataPage(catalog) {
  const published = catalog.files || [],
    limit = 30,
    start = catalogOffset,
    total = catalog.total || 0;
  const form = `<form class="filters" id="catalog-filter"><label class="field">合约或路径<input name="q" placeholder="如 SHFE.au 或 derived" value="${h(catalogQuery)}"></label><label class="field compact">周期<select name="period"><option value="">全部周期</option>${(catalog.periods || []).map((p) => `<option ${p === catalogPeriod ? "selected" : ""}>${h(p)}</option>`).join("")}</select></label><button class="btn">查询</button></form>`;
  return (
    head("行情数据库", btn("导入离线数据", "import", "", "primary", "down")) +
    panel(
      "已导入数据集",
      table(
        ["名称", "类型", "周期", "记录数", "覆盖时间"],
        data.datasets.map((d) => [
          linked("data", d.id, d.name),
          tag(d.kind),
          h(d.period),
          n(d.rows),
          h(d.start?.slice(0, 10)) + " ～ " + h(d.end?.slice(0, 10)),
        ]),
        "暂无已导入数据。",
      ),
    ) +
    panel(
      "本地文件目录",
      `<p class="subtle break mono">${h(data.source_root || "未配置行情根目录")}</p>${form}${table(
        ["合约", "周期", "来源", "行数", ""],
        published.map((f) => [
          `${h(f.symbol)}<small class="muteline">${h(f.path)}</small>`,
          h(f.period),
          h(f.source),
          n(f.rows),
          btn("导入", "import-path", f.path, "slim", "down"),
        ]),
        "目录里没有匹配的文件。",
      )}${total ? `<div class="actions pager">${start ? btn("上一页", "catalog-prev", "", "slim") : "<span></span>"}<small class="subtle">${start + 1} – ${Math.min(start + published.length, total)} / ${n(total)}</small>${start + limit < total ? btn("下一页", "catalog-next", "", "slim") : "<span></span>"}</div>` : ""}`,
    )
  );
}
function library(page) {
  const meta = {
    strategies: ["策略开发", "策略", "strategy", "code"],
    skills: ["Skill Hub", "Skill", "skill", "book"],
    workers: ["Worker 管理", "Worker", "worker", "cpu"],
  }[page];
  const [title, label, act, key] = meta;
  return (
    head(title, btn("新建 " + label, "edit-" + act, "", "primary", "plus")) +
    `<div class="cardlist">${
      data[page]
        .map(
          (item) =>
            `<article class="listcard"><div class="panelhead">${icon(key)}${tag(item.version ? item.version.slice(0, 10) : item.executor || "Codex")}</div><h3>${h(item.id)}</h3>${
              page === "workers"
                ? `<p class="subtle">工作流 · ${h(workflowName(item.workflow))}</p><p class="subtle">已绑定技能</p><div class="actions">${(item.skills || []).map((s) => tag(s)).join("")}</div>`
                : page === "skills"
                  ? `<p class="subtle break">${h(
                      (item.content || "")
                        .split("\n")
                        .find(
                          (s) =>
                            s.trim() &&
                            s.trim() !== "---" &&
                            !s.startsWith("name:"),
                        )
                        ?.replace(/^#+\s*|^description:\s*/, "")
                        .slice(0, 100) || "",
                    )}</p>`
                  : `<p class="subtle mono">target(bars, position, params)</p>`
            }<div class="actions">${btn("编辑", "edit-" + act, item.id, "slim")}${page === "strategies" ? btn("运行回测", "strategy-run", item.id, "slim", "play") : ""}</div></article>`,
        )
        .join("") || empty("尚未创建。")
    }</div>`
  );
}

const maintenance = (() => {
  const drafts = new Map();
  let models = [],
    current = null,
    posting = false,
    activePoll = 0;
  const labels = {
    idle: "就绪",
    running: "执行中",
    cancelling: "正在中断",
    failed: "执行失败",
    interrupted: "已中断",
  };
  const efforts = {
    minimal: "最低",
    low: "低",
    medium: "中",
    high: "高",
    xhigh: "很高",
    max: "最大",
    ultra: "超高",
  };
  function defaultModel(id) {
    return rowId(models, id) || models.find((m) => m.is_default) || models[0];
  }
  function selectModelOptions(selected) {
    return optionList(models, selected, (model) => model.label || model.id);
  }
  function bindEfforts(modelSelect, effortSelect, prior) {
    function fill(previous) {
      const model = rowId(models, modelSelect.value),
        options = model?.efforts || [];
      const chosen = options.includes(previous)
        ? previous
        : model?.default_effort;
      effortSelect.innerHTML = options
        .map(
          (e) =>
            `<option value="${h(e)}" ${e === chosen ? "selected" : ""}>${h(efforts[e] || e)} · ${h(e)}</option>`,
        )
        .join("");
      effortSelect.disabled = options.length === 0;
    }
    fill(prior);
    modelSelect.addEventListener("change", () => fill(effortSelect.value));
  }
  function newChat() {
    if (!models.length) {
      toast("没有可用的 Codex 模型。请刷新模型列表。", true);
      return;
    }
    const model = defaultModel(current?.model);
    const fields =
      field("会话名称", input("title", "", "placeholder=可选"), true) +
      field("模型", select("model", selectModelOptions(model.id))) +
      field("推理强度", select("effort", ""));
    form("新建维护会话", fields, "创建会话", async (fd) => {
      const body = Object.fromEntries(fd.entries());
      if (!body.title?.trim()) delete body.title;
      const chat = await api("maintenance", body);
      return () => go("maintenance", chat.id);
    });
    bindEfforts(
      $("[name=model]", dialogBody),
      $("[name=effort]", dialogBody),
      current?.effort || model.default_effort,
    );
  }
  function chatList(chats, selected) {
    return chats.length
      ? `<nav aria-label="维护会话列表" class="chat-list">${chats
          .map(
            (c) =>
              `<a class="chat-link ${c.id === selected ? "chosen" : ""}" href="#maintenance/${encodeURIComponent(c.id)}" ${c.id === selected ? 'aria-current="page"' : ""}><strong>${h(c.title || "维护会话")}</strong><small>${h(renderDate(c.updated_at))} · ${h(labels[c.status] || c.status)}</small></a>`,
          )
          .join("")}</nav>`
      : empty("还没有维护会话。");
  }
  function messages(chat) {
    const rows = chat?.messages || [];
    if (!rows.length) return empty("发送第一条消息开始维护工作区。");
    return rows
      .map((m) => {
        const role = [
          "user",
          "assistant",
          "activity",
          "system",
          "error",
        ].includes(m.role)
          ? m.role
          : "system";
        const sender = {
          user: "你",
          assistant: "Codex",
          activity: "执行动态",
          system: "会话",
          error: "错误",
        }[role];
        return `<article class="chat-msg ${role}"><div class="msg-meta"><b>${sender}</b><time>${h(renderDate(m.time))}</time>${m.model ? `<small>${h(m.model)}${m.effort ? " · " + h(m.effort) : ""}</small>` : ""}</div><div class="msg-body">${h(m.text)}</div></article>`;
      })
      .join("");
  }
  function panelHtml(index, chat, modelError) {
    const model = defaultModel(chat?.model),
      id = chat?.id || "",
      draft = drafts.get(id);
    const profile = draft?.model || model?.id;
    return (
      head("工作台维护", btn("新建会话", "new-chat", "", "primary", "plus")) +
      `<div class="maintenance-layout" data-chat="${h(id)}">
      <section class="panel chat-sidebar"><div class="panelhead"><h2>Codex 会话</h2></div><div id="chat-index">${chatList(index.chats, id)}</div></section>
      <section class="panel chat-main"><div class="panelhead"><h2 id="chat-title">${h(chat?.title || "新会话")}</h2><span id="chat-status"></span></div>
      <p class="chat-cwd"><span>工作目录</span> <code>${h(index.cwd)}</code></p>
      <div id="chat-log" role="log" aria-live="polite" aria-label="对话与执行动态"></div>
      <form id="chat-composer"><div class="chat-controls">
      ${field("模型", `<select name="model" aria-label="会话模型">${selectModelOptions(profile)}</select>`)}
      ${field("推理强度", '<select name="effort" aria-label="会话推理强度"></select>')}
      </div>
      <label class="field">消息<textarea required rows="3" name="message" placeholder="描述需要检查或修改的工作台功能…">${h(draft?.text || "")}</textarea></label>
      <p id="chat-error" class="errorbox" role="alert" ${modelError ? "" : "hidden"}>${h(modelError || "")}</p>
      <div class="chat-actions"><span class="subtle mono" id="chat-thread">${h(chat?.thread_id || "")}</span><div class="actions"><button type="button" class="btn danger" id="chat-cancel" hidden>中断执行</button><button class="btn primary" id="chat-send">发送消息</button></div></div></form></section></div>`
    );
  }
  function update(chat, initial = false) {
    const log = $("#chat-log");
    if (!log) return;
    const previous = current;
    current = chat;
    const nearEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 55;
    if (
      initial ||
      JSON.stringify(previous?.messages) !== JSON.stringify(chat?.messages)
    ) {
      log.innerHTML = messages(chat);
      if (initial || nearEnd) log.scrollTop = log.scrollHeight;
    }
    const busy = ["running", "cancelling"].includes(chat?.status);
    $("#chat-status").innerHTML = chat
      ? tag(
          labels[chat.status] || chat.status,
          chat.status === "failed" ? "error" : busy ? "warn" : "",
        )
      : "";
    $("#chat-title").textContent = chat?.title || "新会话";
    $("#chat-thread").textContent = chat?.thread_id || "";
    $("#chat-send").disabled = busy || posting || !models.length;
    $("#chat-send").textContent = busy
      ? "正在执行…"
      : posting
        ? "正在发送…"
        : "发送消息";
    $("#chat-cancel").hidden = !busy;
    $("#chat-cancel").disabled = posting || chat?.status === "cancelling";
  }
  function errorText(msg) {
    const el = $("#chat-error");
    if (el) {
      el.textContent = msg;
      el.hidden = !msg;
    }
  }
  async function load(id, ticket) {
    const [index, modelList] = await Promise.all([
      api("maintenance"),
      api("maintenance/models").catch((e) => ({
        models: [],
        error: e.message,
      })),
    ]);
    if (ticket !== paint) return;
    const key = id || index.chats[0]?.id;
    const chat = key
      ? await api("maintenance/" + encodeURIComponent(key))
      : null;
    if (ticket !== paint) return;
    if (key && !id)
      history.replaceState(null, "", "#maintenance/" + encodeURIComponent(key));
    models = modelList.models || [];
    main.innerHTML = panelHtml(index, chat, modelList.error);
    const formEl = $("#chat-composer"),
      box = formEl.elements.message;
    const draft = drafts.get(key || "");
    bindEfforts(
      formEl.elements.model,
      formEl.elements.effort,
      draft?.effort || chat?.effort || defaultModel()?.default_effort,
    );
    const save = () =>
      drafts.set(key || "", {
        text: box.value,
        model: formEl.elements.model.value,
        effort: formEl.elements.effort.value,
      });
    formEl.oninput = save;
    formEl.onchange = save;
    update(chat, true);
    formEl.onsubmit = async (e) => {
      e.preventDefault();
      if (posting || !box.value.trim() || $("#chat-send").disabled) return;
      const text = box.value,
        model = formEl.elements.model.value,
        effort = formEl.elements.effort.value;
      const chosen = { model, ...(effort ? { effort } : {}) };
      posting = true;
      activePoll++;
      update(current);
      errorText("");
      let target = key;
      try {
        if (!target) target = (await api("maintenance", chosen)).id;
        await api("maintenance/" + encodeURIComponent(target) + "/turn", {
          message: text,
          ...chosen,
        });
        if (box.value === text) box.value = "";
        save();
        if (!key) {
          drafts.set(target, drafts.get(""));
          drafts.delete("");
          if (ticket === paint) go("maintenance", target);
        } else if (ticket === paint) {
          const updated = await api("maintenance/" + encodeURIComponent(key));
          if (ticket === paint) update(updated);
        }
      } catch (error) {
        if (ticket === paint) errorText(error.message);
        if (!key && target) {
          drafts.set(target, drafts.get("") || { text, model, effort });
          if (ticket === paint) {
            toast(error.message, true);
            go("maintenance", target);
          }
        }
      } finally {
        posting = false;
        if (ticket === paint) update(current);
      }
    };
    $("#chat-cancel").onclick = async () => {
      if (posting || !current) return;
      posting = true;
      activePoll++;
      update(current);
      try {
        await api("maintenance/" + encodeURIComponent(key) + "/cancel", {});
        if (ticket === paint) {
          const updated = await api("maintenance/" + encodeURIComponent(key));
          if (ticket === paint) update(updated);
        }
      } catch (error) {
        if (ticket === paint) errorText(error.message);
      } finally {
        posting = false;
        if (ticket === paint) update(current);
      }
    };
  }
  async function poll() {
    const [page, key] = route();
    if (
      page !== "maintenance" ||
      !$("#chat-composer") ||
      posting ||
      document.hidden ||
      dialog.open
    )
      return;
    const stamp = ++activePoll,
      ticket = paint;
    try {
      const [index, chat] = await Promise.all([
        api("maintenance"),
        key
          ? api("maintenance/" + encodeURIComponent(key))
          : Promise.resolve(null),
      ]);
      if (ticket !== paint || stamp !== activePoll || posting) return;
      if (!key && index.chats[0]) {
        if (!$("#chat-composer").elements.message.value.trim())
          go("maintenance", index.chats[0].id);
        return;
      }
      const indexEl = $("#chat-index"),
        list = chatList(index.chats, key);
      if (indexEl.innerHTML !== list) indexEl.innerHTML = list;
      update(chat);
    } catch (error) {
      if (ticket === paint && stamp === activePoll) errorText(error.message);
    }
  }
  return { newChat, load, poll };
})();

async function render() {
  const ticket = ++paint;
  let [page, id, other] = route();
  if (!page || page === "content") page = "overview";
  nav(page === "compare" ? "runs" : page);
  const title =
    navSections.flatMap((s) => s[1]).find((n) => n[0] === page)?.[1] ||
    "量化研究工作台";
  document.title = title + " · VOID";
  let html;
  try {
    if (page === "maintenance") {
      charts.clear();
      await maintenance.load(id, ticket);
      return;
    }
    if (page === "overview") {
      const item = data.runs[0] ? await getRun(data.runs[0].id) : null;
      if (ticket !== paint) return;
      charts.clear();
      html = overview(item);
    } else if (page === "runs" && id) {
      const r = await getRun(id);
      if (ticket !== paint) return;
      charts.clear();
      html = runPage(r);
    } else if (page === "compare") {
      const [a, b] = await Promise.all([
        id ? getRun(id) : null,
        other ? getRun(other) : null,
      ]);
      if (ticket !== paint) return;
      charts.clear();
      html = comparePage(a, b);
    } else if (page === "data" && !id) {
      const cat = await api(
        "catalog?" +
          new URLSearchParams({
            period: catalogPeriod,
            q: catalogQuery,
            offset: String(catalogOffset),
            limit: "30",
          }),
      );
      if (ticket !== paint) return;
      charts.clear();
      html = dataPage(cat);
    } else if (page === "tasks" && id) {
      const t = await api("tasks/" + encodeURIComponent(id));
      if (ticket !== paint) return;
      charts.clear();
      html = taskPage(t);
    } else {
      charts.clear();
      if (page === "data") {
        const ds = rowId(data.datasets, id);
        if (!ds) throw Error("找不到数据集");
        html = datasetPage(ds);
      } else if (page === "runs") html = runsPage();
      else if (page === "tasks")
        html =
          head(
            "研究任务",
            btn("新建研究任务", "new-task", "", "primary", "plus"),
          ) + panel("任务记录", taskTable(data.tasks));
      else if (["strategies", "skills", "workers"].includes(page))
        html = library(page);
      else html = head("页面不存在", btn("返回总览", "to-overview"));
    }
    main.innerHTML = html;
    plotAll();
  } catch (e) {
    if (ticket === paint)
      main.innerHTML =
        head("读取页面失败", btn("重新加载", "refresh")) +
        `<p class="errorbox">${h(e.message)}</p>`;
  }
}

function field(label, control, wide = false, hint = "") {
  return `<label class="field ${wide ? "full" : ""}">${h(label)}${control}${hint ? `<small>${h(hint)}</small>` : ""}</label>`;
}
function input(name, value = "", opts = "") {
  return `<input name="${name}" value="${h(value)}" ${opts}>`;
}
function select(name, options) {
  return `<select name="${name}" required>${options}</select>`;
}
function editor(name, value) {
  return `<textarea class="editor" name="${name}" spellcheck="false" required>${h(value)}</textarea>`;
}
function form(title, fields, submit, handler) {
  dialogBody.innerHTML = `<div class="panelhead"><h2 id="dialog-title">${h(title)}</h2><button class="close" type="button" data-act="close" aria-label="关闭">×</button></div><form id="action-form"><div class="formgrid">${fields}</div><p class="errorbox" role="alert" id="form-error" hidden></p><div class="formactions">${btn("取消", "close")}<button class="btn primary" type="submit">${h(submit)}</button></div></form>`;
  dialog.setAttribute("aria-labelledby", "dialog-title");
  if (!dialog.open) dialog.showModal();
  const el = $("#action-form");
  el.onsubmit = async (e) => {
    e.preventDefault();
    if (inFlight) return;
    const submitBtn = $('button[type="submit"]', el),
      err = $("#form-error"),
      original = submitBtn.textContent;
    submitBtn.disabled = true;
    submitBtn.textContent = "正在处理…";
    inFlight = true;
    err.hidden = true;
    try {
      const fd = new FormData(el);
      const action = await handler(fd);
      dialog.close();
      if (action) await action();
    } catch (ex) {
      err.textContent = ex.message;
      err.hidden = false;
      if (!dialog.open) toast(ex.message, true);
    } finally {
      inFlight = false;
      submitBtn.disabled = false;
      submitBtn.textContent = original;
    }
  };
}
function guide(title, msg, actions) {
  dialogBody.innerHTML = `<div class="panelhead"><h2 id="dialog-title">${h(title)}</h2>${btn("关闭", "close", "", "slim")}</div><p>${h(msg)}</p><div class="formactions">${actions}</div>`;
  dialog.setAttribute("aria-labelledby", "dialog-title");
  if (!dialog.open) dialog.showModal();
}
function afterSave(msg, page, id = "") {
  return async () => {
    await state();
    toast(msg);
    const [, curr] = route();
    if (page && (route()[0] !== page || curr !== (id || undefined)))
      go(page, id);
    else await render();
  };
}
function importForm(relative = "") {
  let fields =
    field(
      "本地行情根目录",
      input("source_root", data.source_root, "required"),
      true,
    ) +
    field(
      "文件相对路径",
      input(
        "relative_path",
        relative,
        'placeholder="留空导入最新沪金 60m 主连文件"',
      ),
      true,
    ) +
    field("周期", input("period", "", 'placeholder="按目录推断，如 60m"')) +
    field("时区", input("timezone", "Asia/Shanghai", "required")) +
    field(
      "合约乘数",
      input(
        "multiplier",
        "",
        "type=number step=any min=0 placeholder=按品种推断",
      ),
    ) +
    field(
      "最小变动价位",
      input(
        "tick_size",
        "",
        "type=number step=any min=0 placeholder=按品种推断",
      ),
    );
  form("导入离线数据", fields, "导入并固定版本", async (fd) => {
    const body = Object.fromEntries(fd.entries());
    for (const k of ["period", "multiplier", "tick_size"])
      if (!body[k]) delete body[k];
    const d = await api("import", body);
    return afterSave("已导入 " + d.name, "data", d.id);
  });
}
function runForm(dataset = "", strategy = "") {
  const ds = data.datasets.filter((x) => x.kind === "bar");
  if (!ds.length || !data.strategies.length) {
    guide(
      "创建回测",
      "运行回测需要一份 K 线数据和一个策略。",
      (!ds.length ? btn("导入数据", "import", "", "primary", "down") : "") +
        (!data.strategies.length
          ? btn("新建策略", "edit-strategy", "", "primary", "plus")
          : ""),
    );
    return;
  }
  const fields =
    field("实验名称", input("name", "", "placeholder=可留空"), true) +
    field(
      "数据版本",
      select(
        "dataset_id",
        optionList(ds, dataset, (d) => `${d.name} · ${d.id.slice(-7)}`),
      ),
    ) +
    field(
      "策略",
      select("strategy_id", optionList(data.strategies, strategy)),
    ) +
    field(
      "策略参数 JSON",
      `<textarea name="params" rows="2" spellcheck="false">{}</textarea>`,
      true,
    ) +
    field("起始日期（含）", input("start", "", "type=date")) +
    field("截止日期（不含）", input("end", "", "type=date")) +
    field(
      "初始资金",
      input("capital", 1000000, "type=number step=any min=0.01 required"),
    ) +
    field(
      "每手单边手续费",
      input("fee", 10, "type=number step=any min=0 required"),
    ) +
    field(
      "单边滑点（跳）",
      input("slippage", 1, "type=number step=any min=0 required"),
    );
  form("新建回测", fields, "运行回测", async (fd) => {
    const body = Object.fromEntries(fd.entries());
    try {
      body.params = JSON.parse(body.params);
    } catch {
      throw Error("请输入有效的 JSON 策略参数。");
    }
    if (
      body.params === null ||
      Array.isArray(body.params) ||
      typeof body.params !== "object"
    )
      throw Error("策略参数须为 JSON 对象。");
    for (const k of ["start", "end", "name"]) if (!body[k]) delete body[k];
    if (body.start && body.end && body.end <= body.start)
      throw Error("截止日期须晚于起始日期。");
    for (const k of ["capital", "fee", "slippage"]) body[k] = Number(body[k]);
    const r = await api("runs", body);
    return afterSave("已完成回测", "runs", r.id);
  });
}
function workflowName(kind) {
  return kind === "report" ? "研究报告" : "策略迭代";
}
function taskForm(baseline = "") {
  const available = data.workers.filter(
    (w) => data.runs.length || w.workflow === "report",
  );
  if (!available.length) {
    guide(
      "新建研究任务",
      "策略迭代需要基线回测。配置报告型 Worker 可以直接使用任务输入。",
      (!data.runs.length
        ? btn("创建基线回测", "new-run", "", "primary", "play")
        : "") + btn("创建 Worker", "edit-worker", "", "", "plus"),
    );
    return;
  }
  const fields =
    field(
      "任务目标",
      `<textarea name="goal" placeholder="描述研究问题和期望的交付物" required></textarea>`,
      true,
    ) +
    field(
      "Worker",
      select(
        "worker_id",
        optionList(
          available,
          (available.find((w) => w.workflow !== "report") || available[0]).id,
          (w) => w.id + " · " + workflowName(w.workflow),
        ),
      ),
    ) +
    field(
      "每次执行最多迭代",
      input("max_rounds", 2, "type=number min=1 max=20 required"),
    ) +
    '<label class="field full"><span id="baseline-label"></span><select name="baseline_run_id"></select></label>' +
    '<details class="field full"><summary>任务输入 JSON（可选）</summary><textarea name="inputs" rows="3" aria-label="任务输入 JSON" placeholder="{}" spellcheck="false"></textarea></details>';
  form("新建研究任务", fields, "启动 Worker", async (fd) => {
    const body = Object.fromEntries(fd.entries());
    body.max_rounds = Number(body.max_rounds);
    if (!body.baseline_run_id) delete body.baseline_run_id;
    try {
      body.inputs = JSON.parse(body.inputs.trim() || "{}");
    } catch {
      throw Error("任务输入须为有效的 JSON 对象。");
    }
    if (
      !body.inputs ||
      Array.isArray(body.inputs) ||
      typeof body.inputs !== "object"
    )
      throw Error("任务输入须为 JSON 对象。");
    const task = await api("tasks", body);
    return afterSave("已提交研究任务", "tasks", task.id);
  });
  const worker = $('[name="worker_id"]', dialogBody),
    selection = $('[name="baseline_run_id"]', dialogBody);
  const setWorkflow = () => {
    const report = rowId(available, worker.value)?.workflow === "report";
    const options = optionList(
      data.runs,
      baseline || (!report ? data.runs[0]?.id : ""),
      (r) => `${r.name} · ${r.id.slice(-7)}`,
    );
    $("#baseline-label").textContent = report ? "关联基线（可选）" : "基线回测";
    selection.required = !report;
    selection.innerHTML =
      (report ? '<option value="">不关联基线</option>' : "") + options;
  };
  worker.onchange = setWorkflow;
  setWorkflow();
}
function compareForm(first = "") {
  if (data.runs.length < 2) {
    guide(
      "比较实验",
      "至少需要两次回测才能比较。",
      btn("新建回测", "new-run", "", "primary", "play"),
    );
    return;
  }
  const a = first || data.runs.find((r) => !r.task_id)?.id || data.runs[0].id;
  const other =
    data.runs.find((r) => r.id !== a && r.task_id) ||
    data.runs.find((r) => r.id !== a);
  const label = (r) =>
    `${r.task_id ? "Worker" : "手动"} · ${r.name} · ${r.id.slice(-7)}`;
  const fields =
    field("实验 A", select("a", optionList(data.runs, a, label)), true) +
    field("实验 B", select("b", optionList(data.runs, other.id, label)), true);
  form("比较实验", fields, "查看对比", async (fd) => {
    if (fd.get("a") === fd.get("b")) throw Error("请选择两个不同的实验。");
    return () => {
      location.hash =
        "compare/" +
        encodeURIComponent(fd.get("a")) +
        "/" +
        encodeURIComponent(fd.get("b"));
    };
  });
}
function libraryEditor(type, id) {
  const page = { strategy: "strategies", skill: "skills", worker: "workers" }[
    type
  ];
  const item = rowId(data[page], id);
  const title = { strategy: "策略", skill: "Skill", worker: "Worker" }[type];
  let fields = field(
    title + " ID",
    input(
      "id",
      item?.id || "",
      `pattern="[a-zA-Z0-9][a-zA-Z0-9_\\-]{0,63}" maxlength="64" required placeholder="research-name" ${item ? "readonly" : ""}`,
    ),
    true,
  );
  if (type === "strategy")
    fields += field(
      "策略代码",
      editor(
        "code",
        item?.code ||
          "def target(bars, position, params):\n    return position\n",
      ),
      true,
    );
  if (type === "skill")
    fields += field(
      "SKILL.md",
      editor(
        "content",
        item?.content || "---\nname: research-name\ndescription: \n---\n\n",
      ),
      true,
    );
  if (type === "worker") {
    if (!data.skills.length) {
      guide(
        "创建 Worker",
        "请先在 Skill Hub 中创建技能。",
        btn("新建 Skill", "edit-skill", "", "primary", "plus"),
      );
      return;
    }
    fields += field(
      "工作流",
      select(
        "workflow",
        optionList(
          [
            { id: "strategy_research", name: "策略迭代（修改代码并回测）" },
            { id: "report", name: "研究报告（输出 Markdown）" },
          ],
          item?.workflow || "strategy_research",
        ),
      ),
      true,
    );
    fields += `<fieldset class="field full"><legend>绑定 Skill</legend><div class="checks">${data.skills.map((s) => `<label><input type="checkbox" name="skills" value="${h(s.id)}" ${item?.skills?.includes(s.id) ? "checked" : ""}>${h(s.id)}</label>`).join("")}</div></fieldset>`;
  }
  form((item ? "编辑 " : "新建 ") + title, fields, "保存", async (fd) => {
    const body = Object.fromEntries(fd.entries());
    if (type === "worker") {
      body.skills = fd.getAll("skills");
      if (!body.skills.length) throw Error("请至少选择一项 Skill。");
    }
    await api(page, body);
    return afterSave(title + " 已保存", page);
  });
}
async function showRows(id) {
  const rows = await api(
    "datasets/" + encodeURIComponent(id) + "/rows?limit=15",
  );
  const columns = rows.length ? Object.keys(rows[0]) : [];
  dialogBody.innerHTML = `<div class="panelhead"><h2 id="dialog-title">前 15 条行情</h2>${btn("关闭", "close", "", "slim")}</div>${table(
    columns,
    rows.map((r) => columns.map((k) => h(r[k]))),
    "没有行情记录。",
  )}`;
  dialog.setAttribute("aria-labelledby", "dialog-title");
  if (!dialog.open) dialog.showModal();
}
async function act(action, id) {
  if (inFlight) return;
  if (action.startsWith("to-")) {
    if (dialog.open) dialog.close();
    go(action.slice(3));
    return;
  }
  if (action.startsWith("edit-")) {
    libraryEditor(action.slice(5), id);
    return;
  }
  switch (action) {
    case "new-chat":
      maintenance.newChat();
      break;
    case "close":
      dialog.close();
      break;
    case "refresh":
      await state();
      await render();
      break;
    case "import":
      importForm();
      break;
    case "import-path":
      importForm(id);
      break;
    case "new-run":
      runForm(id);
      break;
    case "strategy-run":
      runForm("", id);
      break;
    case "new-task":
      taskForm(id);
      break;
    case "compare":
      compareForm(id);
      break;
    case "rows":
      await showRows(id);
      break;
    case "pair": {
      const [a, b] = JSON.parse(id);
      location.hash =
        "compare/" + encodeURIComponent(a) + "/" + encodeURIComponent(b);
      break;
    }
    case "catalog-prev":
    case "catalog-next":
      catalogOffset = Math.max(
        0,
        catalogOffset + (action === "catalog-next" ? 30 : -30),
      );
      await render();
      break;
    case "prev-fills":
    case "next-fills":
      fillOffset = Math.max(
        0,
        Math.min(
          Math.floor((lastRun.fills.length - 1) / 40) * 40,
          fillOffset + (action === "next-fills" ? 40 : -40),
        ),
      );
      await render();
      break;
    case "cancel":
      form(
        "取消研究任务",
        `<p class="subtle">取消后，已完成的回测仍可查看。</p>`,
        "取消任务",
        async () => {
          await api("tasks/" + encodeURIComponent(id) + "/cancel", {});
          return afterSave("取消请求已提交", "tasks", id);
        },
      );
      break;
    case "continue":
      form(
        "继续 Codex 会话",
        field(
          "继续研究的目标",
          '<textarea name="message" required></textarea>',
          true,
        ),
        "继续执行",
        async (fd) => {
          await api("tasks/" + encodeURIComponent(id) + "/continue", {
            message: fd.get("message"),
          });
          return afterSave("已提交后续目标", "tasks", id);
        },
      );
      break;
  }
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]");
  if (b)
    act(b.dataset.act, b.dataset.id).catch((ex) => toast(ex.message, true));
});
document.addEventListener("submit", (e) => {
  if (e.target.id === "catalog-filter") {
    e.preventDefault();
    const fd = new FormData(e.target);
    catalogPeriod = fd.get("period");
    catalogQuery = fd.get("q");
    catalogOffset = 0;
    render();
  }
});
dialog.addEventListener("cancel", (e) => {
  if (inFlight) e.preventDefault();
});
$("#menu").onclick = () => {
  const open = $("#sidebar").classList.toggle("open");
  $("#menu").setAttribute("aria-expanded", String(open));
};
window.addEventListener("hashchange", () => {
  $("#sidebar").classList.remove("open");
  $("#menu").setAttribute("aria-expanded", "false");
  window.scrollTo(0, 0);
  if (online) render();
});
let resizeTimer;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(plotAll, 120);
});
async function bootstrap() {
  try {
    await state();
    await render();
  } catch (ex) {
    connection(false);
    main.innerHTML =
      head("连接工作台", btn("重试", "refresh")) +
      `<p class="errorbox">${h(ex.message)}</p>`;
  }
}
bootstrap();
setInterval(maintenance.poll, 2400);
setInterval(async () => {
  if (document.hidden || dialog.open || refreshing || inFlight) return;
  const page = route()[0] || "overview";
  if (online && !["overview", "tasks"].includes(page)) return;
  refreshing = true;
  try {
    const prior = data.tasks.map((t) => [t.id, t.status, t.rounds]).join(),
      existing = data.runs.length,
      wasOnline = online;
    await state();
    const changed =
      prior !== data.tasks.map((t) => [t.id, t.status, t.rounds]).join() ||
      existing !== data.runs.length;
    if (
      !wasOnline ||
      changed ||
      (page === "tasks" &&
        route()[1] &&
        isActive(rowId(data.tasks, route()[1])?.status))
    )
      await render();
  } catch {
    connection(false);
  } finally {
    refreshing = false;
  }
}, 3500);
