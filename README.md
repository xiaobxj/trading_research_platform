# VOID 量化研究工作台

本地运行的离线研究工具。网页、命令行和 Codex worker 共用数据集与回测引擎。首个市场适配器读取天勤沪金离线文件，后端使用 SQLite、Parquet 和 DuckDB，前端在本机提供静态资源。

## 在团队成员的机器上启动

准备 Python 3.11–3.14 和 uv。研究 worker 另需已登录的 Codex CLI，首版已在 macOS arm64、Python 3.13 和 Codex CLI 0.172.0 验证。Codex 调用使用本机登录与网络，行情导入和手动回测均可离线运行。

```sh
uv sync --frozen
uv run python -m workbench serve
```

在浏览器打开 [本地工作台](http://127.0.0.1:8768)。每位成员在自己的机器配置数据根目录。首次启动可以在「数据目录」导入离线文件，也可以直接运行下列命令。

```sh
uv run python -m workbench import --source-root "$HOME/futures-data/data"
uv run python -m workbench show datasets
uv run python -m workbench run --dataset-id <数据集编号> --params '{"lookback":20}' --name '沪金 60m 突破基线'
```

### 登录后自启

手动启动的服务可先用 Ctrl-C 结束。以下命令注册当前 checkout 和虚拟环境的绝对路径。登录启动器仅绑定 127.0.0.1，仓库搬家后需在新路径重新安装。

```sh
uv run python scripts/login_service.py install
uv run python scripts/login_service.py status
uv run python scripts/login_service.py remove
```

日志在 `.void/logs/`。修改后端后再次执行 install 可重载服务，执行前应先让正在运行的任务结束。手动启动可通过 `serve --port` 调整端口，macOS 启动器支持 `install --port`。

## 通过 Codex 迭代工作台

进入侧栏的[工作台维护](http://127.0.0.1:8768/#maintenance)，选择已有会话或新建会话。发送消息前可选择模型和推理强度，选项来自本机 Codex App Server。维护会话以当前 checkout 为工作目录，可按消息要求编辑源码、运行命令和测试。页面记录每轮选择、回复和执行动态；需要停止时点击「中断执行」。再次打开可接着原会话开发。

## 从基线到研究结果

1. 在「数据目录」导入沪金 60m 主连。使用标准目录时可以留空相对路径。也可从覆盖清单选其他合约、周期或 Tick 月文件。
2. 在「回测实验」新建回测，选择策略 `breakout`、数据版本及费用。打开结果可以查看净值、成交和策略源码。
3. 在基线报告内发起研究，选择 `researcher` 并填写目标和最大轮数。worker 创建专属 Codex 会话，生成策略代码，工作台用基线的相同数据、日期、参数、手续费和滑点执行回测，再把实际结果反馈给 worker。
4. 在任务详情查看各轮理由、运行编号、错误和总结。「对比基线」可叠加收益曲线。继续会话会按相同预算开启新一批轮次并保留此前的记录。取消会结束后续迭代，正在计算的单次回测可能先完成。
5. 在「技能库」编辑 skill，在「Worker」页面调整配置。任务提交时固定配置和 skill 正文，后续修改对新任务生效。新策略可通过「策略」页面保存，也可直接维护 Python 文件。

### 共享和复现

Git 跟踪模块、可编辑策略、worker 配置、skill、依赖锁和启动脚本。本机状态默认保存在 `.void/`。行情目录、数据库、会话及凭证保留在成员机器上。选定实验可从网页导出，或使用命令行生成 JSON 报告。

```sh
uv run python -m workbench export <运行编号> experiment.json
uv run python -m workbench replay experiment.json
```

复现者先导入相同相对路径、内容和参数的原始数据。报告内含数据指纹、策略源码、回测配置、逐根净值、成交、费用、订单意图和指标；worker 报告还包括使用的 skill 快照。replay 在本机新建运行并核对指标。Git 仓库可独立于各成员的本地配置迁移。

## 模块和执行口径

公共输入、输出、错误及扩展点见 [模块接口](docs/interfaces.md)。

- **数据**。目录适配器读取覆盖清单，显式导入时固定数据内容。重复导入同一版本返回同一编号，外部补档后可以导入新版本。可查询单个 Tick 或 K 线文件。跨文件组合目前提供沪金 60m 主连适配；原始行情保留供应商字段。
- **信号**。默认是前 20 根高低点突破。策略接收截至当前已结束 K 线的历史，返回目标手数。连续合约的策略行情由原价和当时已生效的换月差计算，第一根回测 bar 以原价为锚。模拟成交使用实际合约原价。
- **撮合与核算**。目标在下一根有成交量的 K 线开盘执行，买卖分别叠加滑点。费用为每手每边固定金额。换月在生效 bar 用旧、新合约各自开盘价平仓并按目标持仓开仓。净值按原始收盘价逐根盯市，期末按市价计值。报告的成交笔数按成交记录数计算，单次反手的数量可以是两手。
- **模型边界**。首版为单条 K 线序列、净持仓、固定合约乘数的研究模型。Tick 可导入与查询，模拟成交使用 K 线。模型假设目标数量可在可交易开盘价成交，未模拟保证金约束、强平、盘口排队、部分成交和按历史日期变动的费率。默认的沪金乘数 1000、每跳 0.02、手续费 10 元/手/边和滑点 1 跳均为可调整的实验设置。结果受样本区间与成本假设影响。
- **会话**。研究 worker 通过本机 Codex App Server 创建与续接工作台会话。模型返回受约束的策略函数，由回测子进程执行。任务状态和事件存入 SQLite，服务重启时未结束任务标记为中断，之后可在网页续接。文件位置可通过 `VOID_HOME` 配置，Codex 路径可通过 `VOID_CODEX` 配置。
- **团队使用边界**。本工作台按单用户本机设计。可编辑策略和 skill 应来自可信团队成员。对外服务部署需要单独的身份、权限与运行时隔离设计。

```sh
uv run python -m unittest discover -s tests -v
```

若要把自己的 skill 配成专门的分析助手，可在 Worker 编辑器选择「报告」工作流。此类任务接收自定义 JSON 输入、可选数据集或基线，按 skill 的要求生成 Markdown。每轮报告都可从任务详情下载。[自定义 worker 输入输出示例](docs/interfaces.md#用自定义-skill-交付其他任务)
