# 公共接口 v1

HTTP 根地址由本机工作台提供，默认是 `http://127.0.0.1:8768`。写请求使用同源 POST 和 `application/json`。所有示例中的编号用本机返回值替换。系统事件时间用含时区的 ISO 时间；天勤源行的 `dt` 用上海本地时间，`datetime_nano` 是 Unix 纳秒。

| 模块 | 输入契约 | 输出契约 |
|---|---|---|
| skillhub | `POST /api/skills/create {id,brief}` 开始创作，`POST /api/skills {id,content}` 手动保存入口文件 | 创作返回 202 和会话编号，手动保存返回 `id,version`。`GET /api/skills` 返回各包的正文、版本和文件清单 |
| database | `POST /api/import {source_root,relative_path?,period?,timezone?,multiplier?,tick_size?}` | 数据集元数据含 `schema_version,id,name,kind,period,rows,start,end,source_sha256,quality,path,timezone,multiplier,tick_size`。相同的输入内容、路径、合约定义及换月材料对应同一版本 |
| strategy | `POST /api/strategies/create {id,brief?,source?}` 启动策略创作，`POST /api/strategies {id,description,parameters,code}` 手动保存 | 创作返回 202 和会话编号。`GET /api/strategies` 返回已入库策略定义及版本。入口 `target(bars, position, params)` 返回整数目标手数 |
| worker | `POST /api/workers {id,workflow,executor,skills:[skill_id,...]}`；`POST /api/tasks {worker_id,goal,inputs?,max_rounds}` | 选择已创建的 workflow，省略 executor 时使用 codex。任务提交返回 202，含 profile、workflow_definition 和各 skill 快照，启动后关联 thread_id |
| dashboard | `GET /api/state`；各模块的查询和变更请求 | 返回 `datasets,tasks,strategies,skills,workers,source_root,catalog`；查看数据、提交任务和编辑配置均调用同一组 HTTP 接口 |

## Skill 包与创作会话

每项技能对应 `skillhub/skills/<id>/`。根目录的 `SKILL.md` 是入口，`agents/openai.yaml`、`scripts/`、`references/` 和 `assets/` 按需提供。其他嵌套普通文件也会纳入版本。文件按原始字节保存，保留可执行标记。清单忽略 Git 元数据、Python 字节码缓存和 `.DS_Store`，遇到符号链接或特殊文件会返回错误。

`GET /api/state` 的 skills 和 `GET /api/skills` 使用同一结构。每项含 `schema_version: 2`、`id`、入口正文 `content`、`version` 和按相对路径排序的 `files`。每个文件记录 `path,size,sha256,executable`。多文件包的版本是清单的 SHA-256，单个普通非可执行入口沿用正文指纹。`GET /api/skills/<id>/file?path=assets/template.png` 可下载原文件。手动保存仅写入入口，已有资源继续保留。

`POST /api/skills/create` 接收新技能的 `id` 和用途说明 `brief`，通过系统的 `skill-creator` 创建 Skill 包。

创作会话的工作目录是 `VOID_HOME/skill-drafts/<会话编号>/`。跨轮草稿可放在 `.draft/<id>/`。成功结束一轮后，若 `<id>/SKILL.md` 已就绪，服务自动校验并将整个 `<id>/` 保存到 Skill Hub。关闭浏览器后，服务仍会完成入库。

创作会话沿用维护会话的查询、续接和中断接口。入库期间状态为 `publishing`，成功后记录 `published_version`。入库失败时保留草稿，会话详情的 `publish_error` 说明原因。可以继续对话修改，也可以用 `POST /api/maintenance/<会话编号>/publish {}` 重试，或补存旧版会话里已完成的技能包。

## 数据输入与查询

覆盖清单使用 UTF-8（支持 BOM）CSV，字段为 `exchange,product,period,source,symbol,rows,first_cst,last_cst,path`。path 相对数据根目录。标准目录是 `交易所/品种/周期/来源/文件`。目录发现与数据固定是两个操作，`GET /api/catalog?q=au&period=60m&offset=0&limit=30` 返回匹配的 `files,total,periods`。也支持显式指定本地 CSV/CSV.gz 相对路径。独立 CSV 没有标准层级时显式传入 period，其他市场可传入时区、乘数和最小价位。

| 数据类型 | 输入字段和约定 | 可用操作 |
|---|---|---|
| K 线 | `dt,symbol,open,high,low,close,volume`。dt 表示 bar 开始，每个数据集是一条时间序列。可保留 `open_oi,close_oi,td` 等源字段 | 导入和查询 |
| Tick | `dt,symbol,id,volume,last_price`。同一合约内 id 唯一，允许同一时刻多条记录。支持纳秒戳、交易日、盘口和持仓等扩展字段。天勤 volume 是交易日累计量 | 查询和质量检查 |
| 沪金连续序列 | 主连 CSV 有 `symbol,raw_open,raw_high,raw_low,raw_close`，同目录有配套的换月明细及对应旧合约开盘行情 | 查询行情与换月映射 |

`GET /api/datasets/<id>` 返回元数据和换月映射。 `GET /api/datasets/<id>/rows?symbol=SHFE.au1606&start=2016-02-01&end=2016-03-01&limit=20` 返回有序行情，区间为左闭右开。显式选择来源可以区分天勤原生、聚合与供应商补档数据。源成交量缺口按上游缺口表汇总，主连的 source_audit 是所选区间该周期的来源审计计数，不等于每个缺口都影响主力。

## 策略

`POST /api/strategies/create` 接收新策略 ID，以及自然语言规则 `brief` 或已有策略文本 `source`，也可同时提供。服务在 `VOID_HOME/strategy-drafts/<会话编号>/` 固定 `strategy-create` 技能包并在每轮调用此快照。导入材料保存在会话的 `import.txt`。成功结束一轮后，服务读取 `strategy.py`，校验完整定义及受限 Python 函数，然后保存到 `strategy/strategies/<id>.py`。同名的不同策略会报告冲突。入库失败时可查询 `publish_error`，继续对话修正，或通过会话的 `publish` 接口重试。会话的 `creator_version` 和 `published_version` 分别记录创作技能和产出策略的版本。

策略的 `description` 用公式或条件描述观察窗口、信号和目标仓位。`parameters` 是有序列表，每项含唯一名称、类型（`integer`、`number` 或 `boolean`）、默认值与说明，无参数时传 `[]`。`code` 是受限 Python 函数。三者共同决定 `version`。例如可以在策略编辑器分别填写这三项，也可以直接维护 `strategy/strategies/<id>.py`，文件依次包含模块说明字符串、字面量 `PARAMETERS` 和函数。

旧版仅含函数的文件可以在策略编辑器补齐描述与参数定义。

## Worker 的迭代协议

「worker 列表」按发起时间展示运行记录。首次提交任务和每次续接各生成一条记录，一次运行可包含多轮迭代。`GET /api/tasks/<id>` 的 `executions` 按发起顺序返回每次运行的指令、状态、本次轮数、发起和结束时间及结果。旧版任务以一条历史汇总展示，此后的续接单独记录。

在「Worker 管理」的「工作流」列表中点击「新建工作流」，填写 ID、名称和工作流说明。新建的自定义工作流默认生成研究报告。例如创建 `coverage_review`，说明填写“先逐项核对覆盖天数，再列出缺口和结论”。保存后，新建或编辑 Worker 即可选择它，并勾选多个 skill。新任务使用提交时保存的工作流说明、执行器和技能，续接沿用原任务快照。

自定义定义保存在 `worker/definitions/<id>.json`，也可通过 `POST /api/workflows` 提交 `id,name,handler,instructions`。报告协议接收模型每轮的 `rationale,content,finish` 并保存 Markdown。旧策略迭代任务可查看历史记录。使用已停用协议的自定义工作流可在编辑器中改为报告工作流。

执行器在 `worker/executors.py` 的 `EXECUTORS` 中注册。当前提供 Codex。新增适配器需实现与研究会话相同的 `open`、`turn` 和 `close` 接口，并提供显示名称 `name`。`GET /api/state` 返回 `workflows` 和 `executors` 供编辑器选择。

提交任务时将所选技能包复制到任务目录的 `skills/<id>/`，各轮及续接使用同一快照。报告任务接收自定义 JSON 对象 `inputs`，可通过 `inputs.dataset_id` 引用数据集元信息和质量摘要。

`GET /api/tasks/<id>` 返回任务、技能快照、事件、运行记录、报告和结论。`POST /api/tasks/<id>/cancel {}` 请求取消当前批次；`POST /api/tasks/<id>/continue {"message":"复核资料"}` 续接同一会话。服务重启后未结束的任务标为中断。

## 工作台开发对话

Codex 在维护或 Skill 创作轮次中通过 `item/tool/requestUserInput` 提问。`GET /api/maintenance/<id>` 的 `pending_questions` 返回当前请求的 `id,blocking,questions`。每个问题保留自己的 ID、选项、自由填写和保密标记。页面通过 `POST /api/maintenance/<id>/answer` 提交，例如 `{"request_id":"question-…","answers":{"format":"表格","note":"按日期排序"}}`。回答会送回原轮次。刷新页面可重新取得待答问题；中断、重启或服务端撤回后，旧请求失效。保密回答会发给 Codex，工作台消息记录仅显示“已隐藏”。

`GET /api/maintenance/models` 返回已登录 Codex 的模型目录。每个模型返回 id、label、efforts、default_effort 和 is_default。`POST /api/maintenance` 接收可选的 title、model 和 effort，返回本地对话编号。第一次发送消息时建立原生 Codex thread。

`POST /api/maintenance/<id>/turn` 接收 `{"message":"请检查……","model":"…","effort":"…"}`，返回 202。模型与强度可逐轮切换，省略时使用会话当前设置。在这个 checkout 下以 workspace-write 权限执行，回复与执行动态写入本机 SQLite。`GET /api/maintenance` 列出对话与工作目录，`GET /api/maintenance/<id>` 返回 messages 和原生 thread_id。`POST /api/maintenance/<id>/cancel {}` 请求中断当前轮次。再次发送消息会续接已有 thread。

在「工作台维护」的会话列表点击「移除」并确认，会删除工作台中的会话和消息。对应接口为 `POST /api/maintenance/<id>/remove {}`，执行中或正在发布技能的会话需等待操作结束。
