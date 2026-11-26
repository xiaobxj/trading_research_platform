# VOID 量化研究工作台

本地运行的离线研究工具。支持本地行情导入、策略管理和自定义 Worker 研究任务。首个市场适配器读取天勤沪金离线文件，后端使用 SQLite、Parquet 和 DuckDB，前端在本机提供静态资源。

## 在团队成员的机器上启动

准备 Python 3.11–3.14 和 uv。研究 worker 另需已登录的 Codex CLI，首版已在 macOS arm64、Python 3.13 和 Codex CLI 0.172.0 验证。Codex 调用使用本机登录与网络，行情导入和查询可离线运行。

```sh
uv sync --frozen
uv run python -m workbench serve
```

在浏览器打开 [本地工作台](http://127.0.0.1:8768)。每位成员在自己的机器配置数据根目录。首次启动可以在「数据」导入离线文件，也可以直接运行下列命令。

```sh
uv run python -m workbench import --source-root "$HOME/futures-data/data"
uv run python -m workbench show datasets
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

## 创建研究任务

1. 在「Skill Hub」手动新建技能，或选择「通过 skill-creator 创建」。填写新 Skill 的 ID 和用途，完成创作并通过校验后，技能包自动入库。
2. 在「Worker 管理」新建工作流，填写报告目标与执行说明，再创建 Worker 并绑定工作流和技能。
3. 在「worker 列表」新建研究任务，填写目标、轮数与可选 JSON 输入。可用 `inputs.dataset_id` 引用已导入的数据集。
4. 在任务详情查看执行记录、结论并下载各轮 Markdown 报告。继续会话会沿用工作流和技能快照，单独记录新一批运行。

在「策略」页点击「用 strategy-create 创建或导入」，填写新策略 ID，描述交易规则、粘贴已有代码或选择文本文件。可在会话中补充条件，草稿通过校验后自动保存到策略库，返回即可查看形式化描述、参数和实现。手动编辑同样可在「策略」页完成。

Worker 配置、工作流和技能可随仓库共享；数据集、任务和历史文件保存在本机，默认目录为 `.void/`。

## 模块和执行口径

公共输入、输出、错误及扩展点见 [模块接口](docs/interfaces.md)。

- **数据**。目录适配器读取覆盖清单，显式导入时固定数据内容。重复导入同一版本返回同一编号，外部补档后可以导入新版本。可查询单个 Tick 或 K 线文件。跨文件组合目前提供沪金 60m 主连适配；原始行情保留供应商字段。
- **会话**。研究 worker 通过本机 Codex App Server 创建与续接工作台会话。每轮按工作流保存报告。任务状态和事件存入 SQLite，服务重启时未结束任务标记为中断，之后可在网页续接。文件位置可通过 `VOID_HOME` 配置，Codex 路径可通过 `VOID_CODEX` 配置。
- **团队使用边界**。本工作台按单用户本机设计。可编辑策略和 skill 应来自可信团队成员。对外服务部署需要单独的身份、权限与运行时隔离设计。

```sh
uv run python -m unittest discover -s tests -v
```
