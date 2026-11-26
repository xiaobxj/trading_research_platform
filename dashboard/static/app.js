"use strict";
const $ = (sel, ctx = document) => ctx.querySelector(sel);
const main = $("#content"),
  dialog = $("#dialog"),
  dialogBody = $("#dialog-body");
const data = {
  datasets: [],
  tasks: [],
  skills: [],
  workers: [],
  workflows: [],
  strategies: [],
  catalog: {},
};
const navItems = [
  ["overview", "总览", "home"],
  ["tasks", "worker 列表", "agent"],
  ["maintenance", "工作台维护", "code"],
  ["data", "数据", "db"],
  ["strategies", "策略", "code"],
  ["skills", "Skill Hub", "book"],
  ["workers", "Worker 管理", "cpu"],
];
const paths = {
  home: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  agent:
    "M6 7h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z M12 4v3 M8 12h.01 M16 12h.01 M9 16h6 M1 11v4 M23 11v4",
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
  catalogQuery = "",
  catalogPeriod = "",
  catalogOffset = 0,
  inFlight = false;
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
  if (!response.ok || obj.error) {
    const error = Error(
      typeof obj.error === "string" ? obj.error : obj.detail || "服务请求失败",
    );
    error.status = response.status;
    throw error;
  }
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
  data.workflows = (next.workflows || []).filter(w => w.id !== w.handler);
  connection(true);
}
function nav(page) {
  $("#navigation").innerHTML = navItems
    .map(
      ([id, name, key]) =>
        `<a href="#${id}" class="navitem ${page === id ? "active" : ""}" ${page === id ? 'aria-current="page"' : ""}>${icon(key)}${name}</a>`,
    )
    .join("");
}
function executionsOf(task) {
  return task.executions ?? [{
    id: task.id, kind: "legacy", instruction: task.goal, status: task.status,
    created_at: task.created_at, finished_at: isActive(task.status) ? null : task.updated_at,
    rounds: task.rounds, result: task.result,
  }];
}
function executionKind(kind) {
  return {submit: "首次运行", continue: "继续会话", legacy: "历史任务汇总"}[kind];
}
function executionTable(tasks, limit) {
  const rows = tasks.flatMap(task =>
    executionsOf(task).slice().reverse().map(execution => ({task, execution}))
  ).sort((a, b) => b.execution.created_at.localeCompare(a.execution.created_at));
  return table(
    ["本次指令", "Worker", "运行方式", "状态", "轮数", "发起时间"],
    rows.slice(0, limit ?? rows.length).map(({task, execution}) => [
      `<a href="#tasks/${encodeURIComponent(task.id)}/${encodeURIComponent(execution.id)}">${h(execution.instruction.length > 100 ? execution.instruction.slice(0, 100) + "…" : execution.instruction)}</a>`,
      h(task.worker_id || "—"),
      h(executionKind(execution.kind)),
      status(execution.status),
      h(execution.rounds),
      h(renderDate(execution.created_at)),
    ]),
    "尚无 Worker 运行记录。",
  );
}
function overview() {
  const ds = data.datasets[0];
  const acts = btn("新建研究任务", "new-task", "", "primary", "plus");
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
    head("总览", acts) +
    `<section class="stats">${stat("数据集版本", n(data.datasets.length), "db")}${stat("Worker", n(data.workers.length), "cpu")}${stat("运行中任务", n(data.tasks.filter((t) => isActive(t.status)).length), "agent")}${stat("可用技能", n(data.skills.length), "book")}</section>` +
    panel("研究数据", summary, btn("查看", "to-data", "", "quiet", "arrow")) +
    panel(
      "worker 列表",
      executionTable(data.tasks, 3),
      btn("全部运行", "to-tasks", "", "quiet", "arrow"),
    )
  );
}
function executionPage(task, id) {
  const run = rowId(executionsOf(task), id);
  if (!run) throw Error("找不到这条运行记录");
  const title = run.kind === "legacy" ? "历史任务汇总" : "Worker 运行详情";
  return head(title, linked("tasks", task.id, "查看任务与执行日志"), "worker 列表") +
    panel("运行记录", info([
      ["Worker", h(task.worker_id)],
      ["所属任务", linked("tasks", task.id, task.goal)],
      ["运行方式", h(executionKind(run.kind))],
      ["状态", status(run.status)],
      ["发起时间", h(renderDate(run.created_at))],
      ["结束时间", h(renderDate(run.finished_at))],
      ["轮数", h(run.rounds)],
    ])) +
    panel("本次指令", `<pre class="code">${h(run.instruction)}</pre>`) +
    (run.result ? panel("运行结果", `<pre class="code">${h(run.result)}</pre>`) : "");
}
function taskPage(t) {
  const definition = t.workflow_definition || workflowFor(t.workflow || t.profile?.workflow);
  const actions = isActive(t.status)
    ? btn("取消任务", "cancel", t.id, "danger")
    : t.can_resume ? btn("继续会话", "continue", t.id, "primary", "plus") : "";
  const logs = (t.events || [])
    .map(
      (e) =>
        `<li><time>${h(renderDate(e.time))}</time><span>${h(e.message)}</span></li>`,
    )
    .join("");
  return (
    head("研究任务详情", actions, "worker 列表") +
    panel(
      "研究目标",
      `<h3 class="break">${h(t.goal)}</h3>${info([
        ["状态", status(t.status)],
        ["Worker", h(t.worker_id)],
        ["工作流", h(definition?.name || t.workflow)],
        ["执行器", h(t.profile?.executor || "codex")],
        ["执行器会话", h(t.thread_id || "尚未建立")],
        ["迭代预算", h(t.max_rounds ?? "—")],
      ])}`,
    ) +
    panel(
      "执行记录",
      logs
        ? `<ol class="logs">${logs}</ol>`
        : empty("正在等待 worker 发送事件。"),
    ) +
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
      btn("预览行情", "rows", ds.id, "", "layers"),
      "数据",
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
    head("数据", btn("导入离线数据", "import", "", "primary", "down")) +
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
const parameterTypes = { integer: "整数", number: "数值", boolean: "布尔值" };

function strategyDescription(strategy) {
  let description = strategy.description;
  // Older services send the whole strategy file, including its module docstring.
  if (description === undefined) {
    const header =
      /^\s*("""|'''|"|')((?:\\[\s\S]|(?!\1)[^\\])*)\1[ \t]*\r?\n\s*PARAMETERS\s*=/u.exec(
        strategy.code || "",
      );
    if (header) {
      const escapes = {
        n: "\n",
        r: "\r",
        t: "\t",
        "\\": "\\",
        '"': '"',
        "'": "'",
      };
      description = header[2].replace(/\\([nrt\\"'])/g, (_, c) => escapes[c]);
    }
  }
  if (!description) {
    return `<p class="subtle">此策略尚未填写形式化描述。</p>`;
  }
  return `<div class="strategy-rule"><strong>形式化描述</strong><p class="strategy-description">${h(description)}</p></div>`;
}

function strategyView(strategy) {
  let params = "";
  if (strategy.definition_error) {
    params = `<p class="errorbox">${h(strategy.definition_error)}</p>`;
  } else if (strategy.parameters?.length) {
    const rows = strategy.parameters.map(p => [h(p.name), h(parameterTypes[p.type]), h(p.default), h(p.description)]);
    params = `<details class="strategy-extra"><summary>参数定义（${rows.length}）</summary>${table(["参数", "类型", "默认值", "说明"], rows, "")}</details>`;
  } else if (strategy.parameters) {
    params = '<p class="subtle">无参数</p>';
  }
  return strategyDescription(strategy) + params +
    `<details class="strategy-extra"><summary>底层代码实现</summary><pre class="code">${h(strategy.code)}</pre></details>`;
}

function skillCard(item) {
  if (item.package_error)
    return `<p class="errorbox">${h(item.package_error)}</p>`;
  const description = (item.content || "")
    .split("\n")
    .find((s) => s.trim() && s.trim() !== "---" && !s.startsWith("name:"))
    ?.replace(/^#+\s*|^description:\s*/, "")
    .slice(0, 160);
  const files = (item.files || []).map((f) => {
    const query = new URLSearchParams({ path: f.path });
    const url = "/api/skills/" + encodeURIComponent(item.id) + "/file?" + query;
    return `<li><a download="${h(f.path.split("/").pop())}" href="${h(url)}">${h(f.path)}</a> <small>${n(f.size)} B</small></li>`;
  });
  return (
    `<p class="subtle break">${h(description || "")}</p>` +
    (files.length
      ? `<details class="skill-files"><summary>包内文件（${n(files.length)}）</summary><ul>${files.join("")}</ul></details>`
      : "")
  );
}

function createSkill() {
  if (!data.skill_package_version) {
    guide(
      "通过 skill-creator 创建",
      "请在本轮对话结束后重启工作台服务，以启用技能包创建接口。",
      "",
    );
    return;
  }
  const fields =
    field(
      "Skill ID",
      input(
        "id",
        "",
        'required pattern="[a-z0-9]+(-[a-z0-9]+)*" maxlength="63" placeholder="quality-review"',
      ),
      true,
      "使用小写字母、数字和连字符。此 ID 也是技能包的目录名。",
    ) +
    field(
      "这个 Skill 用来做什么？",
      '<textarea name="brief" required maxlength="64000" rows="5" placeholder="描述使用场景、输入和期望结果，可列出需要的脚本、模板或参考资料。"></textarea>',
      true,
    );
  form("创建 Skill", fields, "开始创建", async (fd) => {
    const chat = await api("skills/create", Object.fromEntries(fd));
    return () => go("maintenance", chat.id);
  });
}

function createStrategy() {
  if (!data.strategy_creator) {
    guide("创建策略", "请在本轮对话结束后重启工作台服务，以启用 strategy-create。", "");
    return;
  }
  const fields =
    field("新策略 ID", input("id", "", 'required maxlength="64" pattern="[a-zA-Z0-9][a-zA-Z0-9_\\-]{0,63}" placeholder="trend-following"'), true) +
    field("策略规则或导入说明", '<textarea name="brief" maxlength="64000" rows="5" placeholder="描述入场、退出和仓位规则，或粘贴已有策略代码。"></textarea>', true) +
    field("导入已有策略文件（可选）", '<input name="source" type="file" accept=".py,.json,.md,.txt,text/plain">', true, "支持 UTF-8 文本。选择文件后可直接开始导入。");
  form("用 strategy-create 创建或导入策略", fields, "开始", async (fd) => {
    const body = { id: fd.get("id"), brief: fd.get("brief").trim() };
    const file = fd.get("source");
    if (file?.name) {
      if (file.size > 256000) throw Error("策略文件超过大小限制。");
      try {
        body.source = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      } catch {
        throw Error("请提供 UTF-8 编码的文本文件。");
      }
    }
    if (!body.brief && !body.source?.trim()) throw Error("请填写策略规则或选择策略文件。");
    const chat = await api("strategies/create", body);
    return () => go("maintenance", chat.id);
  });
}

function library(page) {
  const meta = {
    strategies: ["策略", "策略", "strategy", "code"],
    skills: ["Skill Hub", "Skill", "skill", "book"],
    workers: ["Worker 管理", "Worker", "worker", "cpu"],
  }[page];
  const [title, label, act, key] = meta;
  const isStrategy = page === "strategies";
  let actions = btn("新建 " + label, "edit-" + act, "", "primary", "plus");
  if (isStrategy)
    actions = btn("手动新建", "edit-strategy") + btn("用 strategy-create 创建或导入", "create-strategy", "", "primary", "plus");
  else if (page === "skills")
    actions = btn("手动新建", "edit-skill") + btn("通过 skill-creator 创建", "create-skill", "", "primary", "plus");
  return (
    head(title, actions) +
    `<div class="cardlist${isStrategy ? " strategy-list" : ""}">${
      data[page]
        .map(
          (item) =>
            `<article class="listcard"><div class="panelhead">${isStrategy ? `<h2>${h(item.id)}</h2>` : icon(key)}${tag(item.version ? item.version.slice(0, 10) : item.executor || "Codex")}</div>${isStrategy ? "" : `<h3>${h(item.id)}</h3>`}${
              page === "workers"
                ? `<p class="subtle">工作流 · ${h(workflowName(item.workflow))}</p><p class="subtle">已绑定技能</p><div class="actions">${(item.skills || []).map((s) => tag(s)).join("")}</div>`
                : page === "skills"
                  ? skillCard(item)
                  : strategyView(item)
            }<div class="actions">${item.package_error ? "" : btn(page === "skills" ? "编辑 SKILL.md" : "编辑", "edit-" + act, item.id, "slim")}${page === "skills" && item.id === "strategy-create" && !item.package_error ? btn("用此 Skill 创建策略", "create-strategy", "", "slim", "plus") : ""}</div></article>`,
        )
        .join("") || empty("尚未创建。")
    }</div>` +
    (page === "workers" && data.executors ? workflowPanel() : "")
  );
}

function workflowPanel() {
  return panel("工作流", table(["名称", "ID", "操作"], data.workflows.map(w => [
    h(w.name) + (w.available === false ? "（协议已停用）" : ""), h(w.id),
    btn("编辑", "edit-workflow", w.id, "slim"),
  ]), "尚无工作流"), btn("新建工作流", "edit-workflow", "", "slim", "plus"));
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
    publishing: "正在入库",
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
            (c) => {
              const title = h(c.title || "维护会话");
              const busy = ["running", "cancelling", "publishing"].includes(c.status);
              return `<div class="chat-row"><a class="chat-link ${c.id === selected ? "chosen" : ""}" href="#maintenance/${encodeURIComponent(c.id)}" ${c.id === selected ? 'aria-current="page"' : ""}><strong>${title}</strong><small>${h(renderDate(c.updated_at))} · ${h(labels[c.status] || c.status)}</small></a>
                <button type="button" class="btn slim danger" data-act="remove-chat" data-id="${h(c.id)}" data-title="${title}" aria-label="移除会话：${title}" ${busy ? 'disabled title="请先中断执行或等待当前轮次结束"' : ""}>移除</button></div>`;
            },
          )
          .join("")}</nav>`
      : empty("还没有维护会话。");
  }
  function removeChat(id, title) {
    const el = form("移除会话", `<p class="field full">将从工作台永久移除「${h(title)}」及其消息记录。</p>`, "确认移除", async () => {
      ++activePoll;
      try {
        await api("maintenance/" + encodeURIComponent(id) + "/remove", {});
      } catch (error) {
        if (error.status === 404)
          throw Error("当前工作台服务尚未加载移除接口。请在维护轮次结束后重启服务，刷新页面再移除。");
        throw error;
      }
      drafts.delete(id);
      return async () => {
        toast("会话已移除");
        if (route()[0] === "maintenance") await render();
      };
    });
    $('button[type="submit"]', el).className = "btn danger";
  }
  const markdown = new marked.Marked({
    renderer: {
      html({ text }) { return h(text); },
      image({ text }) { return h(text); },
    },
  });
  function replyHtml(text) {
    return DOMPurify.sanitize(markdown.parse(text), {
      ALLOWED_TAGS: [
        "p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol",
        "li", "blockquote", "pre", "code", "a", "strong", "em", "del",
        "table", "thead", "tbody", "tr", "th", "td",
      ],
      ALLOWED_ATTR: ["href", "title", "start", "align"],
    });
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
        const body = role === "assistant" ? replyHtml(m.text) : h(m.text);
        return `<article class="chat-msg ${role}"><div class="msg-meta"><b>${sender}</b><time>${h(renderDate(m.time))}</time>${m.model ? `<small>${h(m.model)}${m.effort ? " · " + h(m.effort) : ""}</small>` : ""}</div><div class="msg-body">${body}</div></article>`;
      })
      .join("");
  }
  function panelHtml(index, chat, modelError) {
    const model = defaultModel(chat?.model),
      id = chat?.id || "",
      draft = drafts.get(id);
    const profile = draft?.model || model?.id;
    const authoring = chat?.strategy_id || chat?.skill_id;
    const destination = chat?.strategy_id ? "策略库" : "Skill Hub";
    return (
      head(chat?.strategy_id ? "策略创作" : chat?.skill_id ? "Skill 创作" : "工作台维护", authoring
        ? btn("返回" + destination, chat.strategy_id ? "to-strategies" : "to-skills") : btn("新建会话", "new-chat", "", "primary", "plus")) +
      `<div class="maintenance-layout" data-chat="${h(id)}">
      <section class="panel chat-sidebar"><div class="panelhead"><h2>Codex 会话</h2></div><div id="chat-index">${chatList(index.chats, id)}</div></section>
      <section class="panel chat-main"><div class="panelhead"><h2 id="chat-title">${h(chat?.title || "新会话")}</h2><span id="chat-status"></span></div>
      <p class="chat-cwd">${authoring ? `<span>创作工具</span> <code>${h(chat.creator || "skill-creator")}</code> · ` : ""}<span>${authoring ? "草稿目录" : "工作目录"}</span> <code>${h(chat?.cwd || index.cwd)}</code></p>
      <div id="chat-log" role="log" aria-live="polite" aria-label="对话与执行动态"></div>
      <div id="chat-questions"></div>
      <form id="chat-composer"><div class="chat-controls">
      ${field("模型", `<select name="model" aria-label="会话模型">${selectModelOptions(profile)}</select>`)}
      ${field("推理强度", '<select name="effort" aria-label="会话推理强度"></select>')}
      </div>
      <label class="field">消息<textarea required rows="3" name="message" placeholder="${chat?.strategy_id ? "补充策略规则或参数…" : chat?.skill_id ? "补充需求，或继续修改技能包…" : "描述需要检查或修改的工作台功能…"}">${h(draft?.text || "")}</textarea></label>
      <p id="chat-error" class="errorbox" role="alert" ${modelError ? "" : "hidden"}>${h(modelError || "")}</p>
      <div class="chat-actions"><span class="subtle mono" id="chat-thread">${h(chat?.thread_id || "")}</span><div class="actions"><button type="button" class="btn danger" id="chat-cancel" hidden>中断执行</button><button class="btn primary" id="chat-send">发送消息</button>${authoring ? btn("保存到" + destination, "publish-draft", id) : ""}</div></div></form></section></div>`
    );
  }
  function questionForm(chatId, request) {
    const el = document.createElement("form");
    el.className = "chat-question";
    el.dataset.request = request.id;
    el.innerHTML = request.questions.map((q, i) => {
      const options = q.options || [];
      const choices = options.map((o, j) =>
        `<label><input type="radio" name="choice-${i}" value="${j}" required> <span>${h(o.label)}${o.description ? `<small>${h(o.description)}</small>` : ""}</span></label>`
      ).join("");
      const custom = q.isSecret
        ? `<input name="text-${i}" type="password" autocomplete="off" aria-label="保密回答">`
        : `<textarea name="text-${i}" rows="2" aria-label="填写回答"></textarea>`;
      return `<fieldset><legend>${h(q.question)}</legend>${choices}${options.length && q.isOther ? `<label><input type="radio" name="choice-${i}" value="other" required> 自行填写</label>` : ""}${!options.length || q.isOther ? custom : ""}</fieldset>`;
    }).join("") + '<p class="errorbox" role="alert" hidden></p><button type="submit" class="btn primary">提交回答</button>';
    request.questions.forEach((q, i) => {
      const text = el.elements.namedItem("text-" + i);
      if (!text) return;
      if (!q.options?.length) text.required = true;
      else {
        text.disabled = true;
        el.elements["choice-" + i].forEach(radio => radio.onchange = () => {
          text.disabled = el.elements["choice-" + i].value !== "other";
          text.required = !text.disabled;
          if (!text.disabled) text.focus();
        });
      }
    });
    el.onsubmit = async e => {
      e.preventDefault();
      const button = el.querySelector("button"), error = el.querySelector(".errorbox");
      if (button.disabled) return;
      const values = new FormData(el);
      const answers = Object.fromEntries(request.questions.map((q, i) => {
        const choice = values.get("choice-" + i);
        return [q.id, choice === null || choice === "other" ? values.get("text-" + i) : q.options[Number(choice)].label];
      }));
      button.disabled = true;
      error.hidden = true;
      try {
        await api("maintenance/" + encodeURIComponent(chatId) + "/answer", {request_id: request.id, answers});
        ++activePoll;
        el.remove();
        await poll();
      } catch (err) {
        error.textContent = err.message;
        error.hidden = false;
        button.disabled = false;
      }
    };
    return el;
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
    const requests = chat?.pending_questions || [];
    const questions = $("#chat-questions");
    for (const el of Array.from(questions.children)) {
      if (!requests.some(r => r.id === el.dataset.request)) el.remove();
    }
    for (const request of requests) {
      if (!Array.from(questions.children).some(el => el.dataset.request === request.id))
        questions.append(questionForm(chat.id, request));
    }
    const publishing = chat?.status === "publishing";
    const publishFailed = chat?.status === "idle" && !!chat.publish_error;
    $("#chat-status").innerHTML = chat
      ? tag(
          requests.some(r => r.blocking) ? "等待回答" : chat.published_version ? (chat.strategy_id ? "已保存到策略库" : "已保存到 Skill Hub") : publishFailed ? "入库失败" : labels[chat.status] || chat.status,
          chat.status === "failed" || publishFailed ? "error" : busy || publishing ? "warn" : "",
        )
      : "";
    $("#chat-title").textContent = chat?.title || "新会话";
    $("#chat-thread").textContent = chat?.thread_id || "";
    $("#chat-send").disabled = busy || publishing || posting || !models.length;
    $("#chat-send").textContent = busy
      ? "正在执行…"
      : posting
        ? "正在发送…"
        : "发送消息";
    $("#chat-cancel").hidden = !busy;
    $("#chat-cancel").disabled = posting || chat?.status === "cancelling";
    if (chat?.skill_id || chat?.strategy_id) {
      const publish = $('[data-act="publish-draft"]');
      publish.hidden = chat.status !== "idle" || !!chat.published_version || chat.can_publish === false;
      publish.disabled = posting || publish.hidden;
      publish.textContent = publishFailed ? "重试入库" : chat.strategy_id ? "保存到策略库" : "保存到 Skill Hub";
      if (chat.published_version) {
        $("#chat-send").disabled = true;
        $("#chat-composer").elements.message.disabled = true;
      }
    }
  }
  function errorText(msg) {
    const el = $("#chat-error");
    if (el) {
      el.textContent = msg;
      el.hidden = !msg;
    }
  }
  async function readChat(id) {
    if (!id) return null;
    try {
      return await api("maintenance/" + encodeURIComponent(id));
    } catch (error) {
      if (error.status === 404) return null;
      throw error;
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
    const key = index.chats.some(c => c.id === id) ? id : index.chats[0]?.id;
    const chat = await readChat(key);
    if (ticket !== paint) return;
    if (key && !chat) return render();
    if (key !== id)
      history.replaceState(null, "", key ? "#maintenance/" + encodeURIComponent(key) : "#maintenance");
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
      const [index, chat] = await Promise.all([api("maintenance"), readChat(key)]);
      if (ticket !== paint || stamp !== activePoll || posting) return;
      if (key && !chat) return render();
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
  return { newChat, removeChat, load, poll };
})();

async function render() {
  const ticket = ++paint;
  let [page, id, other] = route();
  if (!page || page === "content") page = "overview";
  nav(page);
  const title =
    navItems.find(([id]) => id === page)?.[1] ||
    "量化研究工作台";
  document.title = title + " · VOID";
  let html;
  try {
    if (page === "maintenance") {
      await maintenance.load(id, ticket);
      return;
    }
    if ((page === "skills" && data.skill_package_version) || (page === "strategies" && data.strategy_creator)) {
      const items = await api(page);
      if (ticket !== paint) return;
      data[page] = items;
      html = library(page);
    } else if (page === "overview") {
      html = overview();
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
      html = dataPage(cat);
    } else if (page === "tasks" && id) {
      const t = await api("tasks/" + encodeURIComponent(id));
      if (ticket !== paint) return;
      html = other ? executionPage(t, other) : taskPage(t);
    } else {
      if (page === "data") {
        const ds = rowId(data.datasets, id);
        if (!ds) throw Error("找不到数据集");
        html = datasetPage(ds);
      } else if (page === "tasks")
        html =
          head(
            "worker 列表",
            btn("新建研究任务", "new-task", "", "primary", "plus"),
          ) + panel("运行记录", executionTable(data.tasks));
      else if (["strategies", "skills", "workers"].includes(page))
        html = library(page);
      else html = head("页面不存在", btn("返回总览", "to-overview"));
    }
    main.innerHTML = html;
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
  return `<textarea class="editor" name="${name}" spellcheck="false" required>\n${h(value)}</textarea>`;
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
  return el;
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
function parameterInput(name, type, value) {
  if (type === "boolean") {
    return select(
      name,
      optionList([{ id: "true" }, { id: "false" }], String(value)),
    );
  }
  return input(
    name,
    value,
    `type="number" step="${type === "integer" ? "1" : "any"}" required`,
  );
}

function parameterValue(type, value) {
  if (type === "boolean") return value === "true";
  const parsed = Number(value);
  if (
    !value.trim() ||
    !Number.isFinite(parsed) ||
    (type === "integer" && !Number.isSafeInteger(parsed))
  )
    throw Error("请输入有效的参数数值，整数须在浏览器可精确表示的范围内。");
  return parsed;
}

function workflowFor(id) {
  return rowId(data.workflows, id) || (id === "report" ? {id, name: "研究报告", handler: "report"} : null);
}
function workflowName(id) {
  return workflowFor(id)?.name || id;
}
function taskForm() {
  const available = data.workers.filter(w => workflowFor(w.workflow)?.handler === "report");
  if (!available.length) {
    guide("新建研究任务", "请先配置可运行的 Worker。", btn("创建 Worker", "edit-worker", "", "primary", "plus"));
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
          available[0].id,
          (w) => w.id + " · " + workflowName(w.workflow),
        ),
      ),
    ) +
    field(
      "每次执行最多迭代",
      input("max_rounds", 2, "type=number min=1 max=20 required"),
    ) +
    '<details class="field full"><summary>任务输入 JSON（可选）</summary><textarea name="inputs" rows="3" aria-label="任务输入 JSON" placeholder="{}" spellcheck="false"></textarea></details>';
  form("新建研究任务", fields, "启动 Worker", async (fd) => {
    const body = Object.fromEntries(fd.entries());
    body.max_rounds = Number(body.max_rounds);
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
}
function parameterRow(
  p = { name: "", type: "integer", default: 0, description: "" },
) {
  const types = Object.entries(parameterTypes).map(([id, name]) => ({
    id,
    name,
  }));
  return `<div class="parameter-row">${field("参数名", input("paramName", p.name, 'required placeholder="lookback"'))}
    ${field("类型", select("paramType", optionList(types, p.type)))}
    ${field("默认值", parameterInput("paramDefault", p.type, p.default))}
    ${field("参数说明", input("paramDescription", p.description))}
    <button type="button" class="btn slim remove-param">移除参数</button></div>`;
}

function bindParameterEditor(el) {
  const rows = $(".parameter-rows", el);
  $(".add-param", el).onclick = () => {
    rows.insertAdjacentHTML("beforeend", parameterRow());
    $('[name="paramName"]', rows.lastElementChild).focus();
  };
  rows.addEventListener("click", (event) => {
    if (event.target.closest(".remove-param"))
      event.target.closest(".parameter-row").remove();
  });
  rows.addEventListener("change", (event) => {
    if (event.target.name !== "paramType") return;
    const control = $(
      '[name="paramDefault"]',
      event.target.closest(".parameter-row"),
    );
    const type = event.target.value;
    const value = type === "boolean" ? false : Number(control.value) || 0;
    control.outerHTML = parameterInput("paramDefault", type, value);
  });
}

function libraryEditor(type, id) {
  if (type === "strategy" && !data.strategy_definition_version) {
    guide(
      "策略",
      "当前服务使用旧版策略接口。请在本轮对话结束后重启工作台服务，再编辑策略。",
      "",
    );
    return;
  }
  const page = { strategy: "strategies", skill: "skills", worker: "workers", workflow: "workflows" }[
    type
  ];
  const item = rowId(data[page], id);
  const title = { strategy: "策略", skill: "Skill", worker: "Worker", workflow: "工作流" }[type];
  let fields = field(
    title + " ID",
    input(
      "id",
      item?.id || "",
      `pattern="[a-zA-Z0-9][a-zA-Z0-9_\\-]{0,63}" maxlength="64" required placeholder="research-name" ${item ? "readonly" : ""}`,
    ),
    true,
  );
  if (type === "strategy") {
    if (item?.definition_error) fields += `<p class="errorbox">${h(item.definition_error)}</p>`;
    fields += field(
      "形式化描述",
      `<textarea name="description" rows="4" required placeholder="定义变量、信号条件及各条件对应的目标仓位。">${h(item?.description ?? (item ? "" : "每根 K 线收盘时，目标仓位等于当前仓位。"))}</textarea>`,
      true,
    );
    fields += `<fieldset class="strategy-fields"><legend>参数定义</legend><div class="parameter-rows">${(item?.parameters || []).map(parameterRow).join("")}</div>
      <button type="button" class="btn slim add-param">添加参数</button></fieldset>`;
    fields += field(
      "底层代码实现",
      editor(
        "code",
        item?.code ||
          "def target(bars, position, params):\n    return position\n",
      ),
      true,
      "target(bars, position, params) 返回整数目标仓位。通过 params 读取上方定义的参数。",
    );
  }
  if (type === "skill")
    fields += field(
      "SKILL.md",
      editor(
        "content",
        item?.content || "---\nname: research-name\ndescription: \n---\n\n",
      ),
      true,
    );
  if (type === "workflow") {
    fields += field("名称", input("name", item?.name || "", 'required maxlength="100"'), true);
    fields += field("工作流说明", `<textarea name="instructions" rows="5" maxlength="16000" required placeholder="描述执行步骤、判断条件和交付要求。">${h(item?.instructions || "")}</textarea>`, true);
  }
  if (type === "worker") {
    const availableSkills = data.skills.filter((skill) => !skill.package_error);
    if (!availableSkills.length) {
      guide(
        "创建 Worker",
        "请先在 Skill Hub 中创建技能。",
        btn("通过 skill-creator 创建", "create-skill", "", "primary", "plus"),
      );
      return;
    }
    const choices = data.workflows.filter(w => w.handler === "report");
    if (!choices.length) {
      guide("创建 Worker", "请先创建工作流。", btn("新建工作流", "edit-workflow", "", "primary", "plus"));
      return;
    }
    fields += field(
      "工作流",
      select(
        "workflow",
        optionList(choices, item?.workflow),
      ),
      true,
    );
    if (data.executors) fields += field("执行器", select(
      "executor", optionList(data.executors, item?.executor || "codex"),
    ));
    fields += `<fieldset class="field full"><legend>绑定 Skill（可多选）</legend><div class="checks">${availableSkills.map((s) => `<label><input type="checkbox" name="skills" value="${h(s.id)}" ${item?.skills?.includes(s.id) ? "checked" : ""}>${h(s.id)}</label>`).join("")}</div></fieldset>`;
  }
  const el = form(
    (item ? "编辑 " : "新建 ") + title,
    fields,
    "保存",
    async (fd) => {
      let body = Object.fromEntries(fd.entries());
      if (type === "workflow") body.handler = "report";
      if (type === "strategy") {
        const types = fd.getAll("paramType");
        const defaults = fd.getAll("paramDefault");
        const descriptions = fd.getAll("paramDescription");
        const parameters = fd.getAll("paramName").map((name, i) => ({
          name: name.trim(),
          type: types[i],
          default: parameterValue(types[i], defaults[i]),
          description: descriptions[i].trim(),
        }));
        body = {
          id: body.id,
          description: body.description,
          parameters,
          code: body.code,
        };
      }
      if (type === "worker") {
        const selected = fd.getAll("skills");
        const previous = item?.skills || [];
        body.skills = [...previous.filter(s => selected.includes(s)), ...selected.filter(s => !previous.includes(s))];
        if (!body.skills.length) throw Error("请至少选择一项 Skill。");
      }
      await api(page, body);
      return afterSave(title + " 已保存", type === "workflow" ? "workers" : page);
    },
  );
  if (type === "strategy") bindParameterEditor(el);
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
async function act(action, id, title) {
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
    case "create-skill":
      createSkill();
      break;
    case "create-strategy":
      createStrategy();
      break;
    case "publish-draft":
      inFlight = true;
      try {
        const saved = await api("maintenance/" + encodeURIComponent(id) + "/publish", {});
        await afterSave(saved.strategy_id ? "策略已保存" : "技能包已保存", saved.strategy_id ? "strategies" : "skills")();
      } finally {
        inFlight = false;
      }
      break;
    case "new-chat":
      maintenance.newChat();
      break;
    case "remove-chat":
      maintenance.removeChat(id, title);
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
    case "new-task":
      taskForm();
      break;
    case "rows":
      await showRows(id);
      break;
    case "catalog-prev":
    case "catalog-next":
      catalogOffset = Math.max(
        0,
        catalogOffset + (action === "catalog-next" ? 30 : -30),
      );
      await render();
      break;
    case "cancel":
      form(
        "取消研究任务",
        `<p class="subtle">取消后，已保存的交付物仍可查看。</p>`,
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
    act(b.dataset.act, b.dataset.id, b.dataset.title).catch((ex) => toast(ex.message, true));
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
  const refreshLibrary = online && ((page === "skills" && data.skill_package_version) || (page === "strategies" && data.strategy_creator));
  if (online && !refreshLibrary && !["overview", "tasks"].includes(page)) return;
  refreshing = true;
  try {
    if (refreshLibrary) {
      const ticket = paint;
      const items = await api(page);
      if (ticket === paint && !dialog.open && JSON.stringify(items) !== JSON.stringify(data[page])) {
        data[page] = items;
        main.innerHTML = library(page);
      }
      return;
    }
    const prior = data.tasks.map((t) => [t.id, t.status, t.updated_at, t.executions?.length]).join(),
      wasOnline = online;
    await state();
    const changed =
      prior !== data.tasks.map((t) => [t.id, t.status, t.updated_at, t.executions?.length]).join();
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
