# 公共接口 v1

HTTP 根地址由本机工作台提供，默认是 `http://127.0.0.1:8768`。写请求使用同源 POST 和 `application/json`。所有示例中的编号用本机返回值替换。数量、费用、价格、滑点使用数值；返回的 `*_pct` 单位为百分点（例如 5 表示 5%）。系统事件时间用含时区的 ISO 时间；天勤源行的 `dt` 用上海本地时间，`datetime_nano` 是 Unix 纳秒。

| 模块 | 输入契约 | 输出契约 |
|---|---|---|
| skillhub | `POST /api/skills {id,content}`；id 为英文、数字、连字符、下划线 | 保存 `skillhub/skills/<id>/SKILL.md`，返回 `id,version`（内容 SHA-256）。GET /api/state 的 skills 包含正文 |
| database | `POST /api/import {source_root,relative_path?,period?,timezone?,multiplier?,tick_size?}` | 数据集元数据含 `schema_version,id,name,kind,period,rows,start,end,source_sha256,quality,path,timezone,multiplier,tick_size`。相同的输入内容、路径、合约定义及换月材料对应同一版本 |
| strategy | `POST /api/strategies {id,code}`；策略入口 `target(bars, position, params)` | 保存策略源码并返回内容版本。每根 K 线返回有符号的整数目标手数，零为空仓 |
| backtest | `POST /api/runs {dataset_id,strategy_id,name?,params?,capital?,fee?,slippage?,start?,end?}` | 201 返回运行摘要。详情含数据/策略版本、参数、完整代码、orders、fills、equity 和 metrics |
| worker | `POST /api/workers {id,skills:[skill_id,...]}`；`POST /api/tasks {worker_id,goal,baseline_run_id,max_rounds}` | 配置保存 `schema_version,id,executor,skills`。任务提交返回 202 含 `id,status,baseline_run_id,dataset_id,skills,profile`，启动后关联 `thread_id` |
| dashboard | `GET /api/state`；各模块的查询和变更请求 | 返回 `datasets,runs,tasks,strategies,skills,workers,source_root,catalog`；查看结果、对比、提交任务和编辑配置均调用同一组 HTTP 接口 |

## 数据输入与查询

覆盖清单使用 UTF-8（支持 BOM）CSV，字段为 `exchange,product,period,source,symbol,rows,first_cst,last_cst,path`。path 相对数据根目录。标准目录是 `交易所/品种/周期/来源/文件`。目录发现与数据固定是两个操作，`GET /api/catalog?q=au&period=60m&offset=0&limit=30` 返回匹配的 `files,total,periods`。也支持显式指定本地 CSV/CSV.gz 相对路径。独立 CSV 没有标准层级时显式传入 period，其他市场可传入时区、乘数和最小价位。

| 数据类型 | 输入字段和约定 | 可用操作 |
|---|---|---|
| K 线 | `dt,symbol,open,high,low,close,volume`。dt 表示 bar 开始，每个数据集是一条时间序列。可保留 `open_oi,close_oi,td` 等源字段 | 查询、手动回测、worker 回测 |
| Tick | `dt,symbol,id,volume,last_price`。同一合约内 id 唯一，允许同一时刻多条记录。支持纳秒戳、交易日、盘口和持仓等扩展字段。天勤 volume 是交易日累计量 | 查询和质量检查 |
| 沪金连续序列 | 主连 CSV 有 `symbol,raw_open,raw_high,raw_low,raw_close`，同目录有配套的换月明细及对应旧合约开盘行情 | 以真实合约进行换月撮合，按时间顺序构造用于信号计算的价差调整序列 |

`GET /api/datasets/<id>` 返回元数据和换月映射。 `GET /api/datasets/<id>/rows?symbol=SHFE.au1606&start=2016-02-01&end=2016-03-01&limit=20` 返回有序行情，区间为左闭右开。显式选择来源可以区分天勤原生、聚合与供应商补档数据。源成交量缺口按上游缺口表汇总，主连的 source_audit 是所选区间该周期的来源审计计数，不等于每个缺口都影响主力。

## 策略与回测

策略使用受限 Python 函数。bars 是按时间排序的列表，可访问 `time,symbol,open,high,low,close,volume`。position 是当前整手净持仓，params 是用户提供的数值或布尔参数字典。支持切片、循环、生成式、四则运算、字典 get，以及 abs/all/any/bool/enumerate/float/int/len/max/min/range/round/sum/zip。策略须保持确定性。首版策略使用有界回看来控制运行时间。

```python
def target(bars, position, params):
    length = int(params.get("window", 10))
    if len(bars) <= length:
        return 0
    return int(bars[-1]["close"] > bars[-1 - length]["close"])
```

```json
{"dataset_id":"ds-…","strategy_id":"breakout","params":{"lookback":20},"capital":1000000,"fee":10,"slippage":1,"name":"沪金突破基线"}
```

`GET /api/runs/<id>` 返回 orders（信号 bar 和目标仓位）、fills（time、symbol、有符号 qty、含滑点 price、fee、reason）、equity（time、收盘权益、position）和 metrics（return_pct、max_drawdown_pct、end_equity、trades、costs、bars）。equity.time 为该根 bar 的起始标签。总交易成本包括手续费和滑点。 `GET /api/runs/<id>/export` 返回 `void.research-run.v1` 格式的完整实验。strategy 文件可继续修改，既有报告保留原始代码。

## Worker 的迭代协议

1. 任务固定基线和相关 skill 的内容及指纹。在独立工作目录通过 App Server 建立或续接该任务的 Codex thread。
2. 平台发送任务指令、skill、当前源代码及实测指标。每轮模型返回结构化对象 `{rationale,code,finish}`。候选代码落入任务目录，静态校验通过后进入独立回测进程。
3. 回测记录写入相同任务的 run_id 和原始配置；成功或失败的结果作为下一轮输入。成功后可由 finish 提前收敛，最多执行提交的轮数。总结只在收到真实结果后生成。
4. `GET /api/tasks/<id>` 返回任务配置、固定的 skills、events、runs、thread_id、轮次计数和最终 result。 `POST /api/tasks/<id>/cancel {}` 取消后续迭代，`POST /api/tasks/<id>/continue {"message":"继续验证退出周期"}` 在原会话内开始下一批。服务重启可从已保存的结果继续。
5. 状态为 queued / running / cancelling / completed / failed / cancelled / interrupted。每个任务同时至多运行一个批次，失败后可查看原因并继续。worker 的专长由 skillhub 的内容与 worker profile 绑定关系确定。

## 失败示例

错误响应统一为 `{"error":"原因"}`。时间区间无行情、数据缺字段、重复 bar、策略语法不支持或错误的轮数等返回 400。找不到数据集、策略文件或任务返回 404。不符合本机同源写入条件返回 403。任务被受理后模型错误或候选回测失败通过任务状态和事件反馈。

例如，在 Tick 数据集上发起 bar 回测会返回 400，当前报错是「此引擎使用 K 线撮合，Tick 可在数据目录查询」。对已有任务重复点击继续时，运行中的批次会返回 400。团队可以通过新增数据源适配器、策略文件和 skill 扩充这些能力。

### 用自定义 skill 交付其他任务

Worker 配置可通过 `workflow` 指定平台执行协议。默认的 `strategy_research` 将每一轮的代码交由引擎运行。选择 `report` 可以用同一套会话、轮数、续接与版本固定机制处理其他研究任务。报告任务可以直接使用自定义 JSON 对象 `inputs`，也可以通过 `inputs.dataset_id` 取得数据集元信息和质量摘要，或通过 `baseline_run_id` 引用回测结果。模型根据输入材料交付 Markdown，每一轮存档并在 dashboard 显示。报告输入需要包含分析所需的材料；要新增特定可执行工具，可在 `worker/workflows.py` 注册工作流。

示例：先在 skillhub 创建 `quality-review`，定义团队约定的质量判读规则和报告格式；再注册此配置并提交任务。

```json
{"id":"quality-reviewer","workflow":"report","skills":["quality-review"]}
```

```json
{"worker_id":"quality-reviewer","goal":"按照团队规则审阅这批行情的覆盖情况","inputs":{"dataset_id":"ds-…","用途":"小时级趋势研究"},"max_rounds":1}
```

任务详情的 `artifacts` 是 `[{round,content}]`。策略研究任务的交付物通过 `runs` 引用。两个工作流共用相同的 worker 管理接口。

## 工作台开发对话

`GET /api/maintenance/models` 返回已登录 Codex 的模型目录。每个模型返回 id、label、efforts、default_effort 和 is_default。`POST /api/maintenance` 接收可选的 title、model 和 effort，返回本地对话编号。第一次发送消息时建立原生 Codex thread。

`POST /api/maintenance/<id>/turn` 接收 `{"message":"请检查……","model":"…","effort":"…"}`，返回 202。模型与强度可逐轮切换，省略时使用会话当前设置。在这个 checkout 下以 workspace-write 权限执行，回复与执行动态写入本机 SQLite。`GET /api/maintenance` 列出对话与工作目录，`GET /api/maintenance/<id>` 返回 messages 和原生 thread_id。`POST /api/maintenance/<id>/cancel {}` 请求中断当前轮次。再次发送消息会续接已有 thread。
