# tsz-agent

天生会背的 Agent 服务。新版智能词库从 `v2` 进入 Super-Agent，总调度器读取词库与词典资料，按依赖执行各内容板块的 Agent，并将可编辑的结果交给后台草稿。原有 `v1` 助手和命题协议由兼容路由提供。

## 当前交付边界

本仓实现 API、PostgreSQL 持久化任务、独立 worker、DeepSeek/PydanticAI 适配、库内引用校验、审核事件与案例检索、离线评测入口、迁移、契约和容器配置。

tsz-rust 已实现三个内部词库接口、生成委托与审核反馈投递；tsz 已实现后台题库审核和 C 端单选学习链路。Agent 仍只通过受委托接口读取词库，不直连业务库。已有小规模真实模型与跨端验收记录，但不代表大样本命题质量或当前线上版本已经验收；本轮检索优化的验证范围见 [对接约定](docs/integration.md#检索策略与验证)。

## 运行

需要 Python 3.13、uv，以及独立的 Agent PostgreSQL 数据库。复制 `.env.example` 为 `.env`，配置数据库、两个不同方向的随机服务凭据（至少 32 字符）、tsz-rust 地址及 `DEEPSEEK_API_KEY`。密钥仅用于服务调用，不进入模型上下文。

```sh
uv sync --locked
uv run --env-file .env alembic upgrade head
uv run uvicorn tsz_agent.app:create_app --factory --host 127.0.0.1 --port 8390
```

使用旧版命题队列时，在另一个终端运行 worker：

```sh
uv run python -m tsz_agent.worker
```

启动 API/worker 不自动迁移。worker 需要配置 DeepSeek、OpenCode 或启用 ChatGPT；`/readyz` 只检查 API 数据库及表可用，不代表词库接口或模型已联通。

## 本机 ChatGPT 账号登录

支持 DeepSeek、OpenCode 和个人 ChatGPT 账号并存。ChatGPT 通过官方 Sign in with ChatGPT 授权套餐调用，不需要 OpenAI API Key，也不读取 Codex 的登录凭据。配套新版后台在「个人设置 → 模型账号」管理账号，在「出题模型」测试和选择模型；也可使用本机命令行。三端接口、权限与兼容说明见[后台登录接入记录](docs/features/chatgpt-admin/README.md)。

```sh
uv run python -m tsz_agent.auth login chatgpt
uv run python -m tsz_agent.auth status chatgpt
uv run python -m tsz_agent.auth models chatgpt
```

在本机浏览器完成账号登录与套餐使用授权。默认凭据目录为 `~/.config/tsz-agent/chatgpt`，目录权限 `0700`，凭据文件 `0600`，不要提交或共享。可用 `--auth-dir /absolute/private/path` 或环境变量 `TSZ_AGENT_CHATGPT_AUTH_DIR` 指定独立目录；从 `.env` 加载该变量时命令需加 `uv run --env-file .env`。API 与 worker 必须使用同一目录。

ChatGPT 登录默认启用，无需额外设置环境变量；如需关闭，在 `.env` 设置 `TSZ_AGENT_CHATGPT_ENABLED=false` 后重启 API/worker。模型目录来自当前账号的授权结果，不硬编码模型名；先调用 `POST /v1/model-probes` 显式探测，待 `GET /v1/model-probes` 中相应模型为 `available`，再用已有 `PUT /v1/model-selection` 选择：

```json
{"source":"chatgpt","provider_id":"<已登录账号的 client_id>","model_id":"<目录返回的 model_id>"}
```

内部接口继续要求 `TSZ_AGENT_API_TOKEN`。模型列表不等于推理成功；探测会使用套餐额度。可用下面的命令管理多个已授权账号，`--account` 使用 `status` 返回的 `client_id`：

```sh
uv run python -m tsz_agent.auth login chatgpt --account <client_id>
uv run python -m tsz_agent.auth use chatgpt --account <client_id>
uv run python -m tsz_agent.auth logout chatgpt --account <client_id>
```

`login` 不指定账号时添加账号，指定时重新授权原账号；只有身份验证成功才替换凭据。切换账号后重新探测与选择，任务创建时固定账号和模型，旧任务继续绑定原账号。退出会尝试远端撤销，再清除本地 token，保留注册关系；远端撤销未确认会明确提示。登录过期、撤销、无套餐授权或额度耗尽时停止该路径，不自动更换账号或切到付费 API。

ChatGPT 路径使用 `store=false` 的流式 Responses API，不执行工具，只接受最终完成事件中的文本 JSON。已知 token 与缓存回执写入原有账本，套餐费用保持 `null`。当前官方预览不支持 `max_output_tokens`，本地预算只能限制后续调用并在回执超额时拒绝结果，**不能保证供应商单次硬 token 上限**；超时、断流及取消也不代表未消费额度。请在 [ChatGPT Usage](https://chatgpt.com/settings/usage) 设置应用使用限制。

该实现用于符合官方条件的个人本地/自托管使用；商业或远程托管应用须另行确认接入资格。协议依据：[官方授权流程](https://developers.openai.com/siwc/token-sharing-open-source/sign-in)、[套餐调用限制](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations)。服务器继续使用原已选择的模型；需要关闭 ChatGPT 登录入口时显式设置 `TSZ_AGENT_CHATGPT_ENABLED=false`。本次无需新增数据库迁移。

## 自托管服务器上的 ChatGPT 登录

服务器使用 `TSZ_AGENT_CHATGPT_LOGIN_MODE=ssh`；本机开发继续使用默认 `local`。`deploy/compose.yaml` 默认启用服务器模式，并为 API/worker 挂载同一个私有 `chatgpt-auth` 卷。新安装按文件中的命令使用 `--project-name tsz-agent`；已有部署保留原项目名，登录时用 `--container` 指定实际 API 容器。镜像中目录为 `/var/lib/tsz-agent/chatgpt`，属主为运行用户，目录/文件权限为 `0700`/`0600`。已有绑定目录也可继续使用，但必须让 API、worker 和容器内命令读取相同路径。

在**你的电脑**的本任务 Agent checkout 中，使用已有 SSH 配置运行（SSH 主机名按部署环境替换）：

```bash
uv run python -m tsz_agent.auth login chatgpt --ssh-host tshb-test
```

默认目标容器是 `tsz-agent-api-1`；自定义容器名时加 `--container <名称>`。SSH 用户必须能执行该容器中的命令；程序保留 SSH 主机校验，不关闭验证，也不读取服务器 `.env` 或向本机分发服务 token。

程序先在服务器持久化主机身份及短期交接记录，再在本机启动原有官方 PKCE/OIDC 登录。只把本次选中账号通过 SSH 标准输入交给服务器；服务器保留自身 host ID、其他账号和当前选择。空账号库自动选中首个账号；添加其他账号后，在后台显式切换。指定已有 `client_id` 可重新授权同一账号：

```bash
uv run python -m tsz_agent.auth login chatgpt --ssh-host tshb-test --account <client_id>
```

成功后本机暂存凭据自动删除，后续仅服务器刷新。交接结果未知时，私有暂存包保留在本机凭据目录的 `handoffs/<交接ID>/`，目录/文件权限为 `0700`/`0600`；按终端提示恢复或取消，不要手工复制 token：

```bash
uv run python -m tsz_agent.auth login chatgpt --ssh-host tshb-test --resume <交接ID>
```

```bash
uv run python -m tsz_agent.auth login chatgpt --ssh-host tshb-test --cancel-handoff <交接ID>
```

恢复会先确认服务器回执，已完成的交接只返回结果，不覆盖服务器后来轮转的 token。取消不会撤销一个已经完成迁移的共享会话；已完成时仅确认结果并清除本机副本。退出或其他重授权会阻止迟到交接重新写回旧凭据。待提交交接有效期 10 分钟，超时后需重新授权。

回到「个人设置 → 模型账号」刷新并选择账号，再到「出题模型」测试和保存。服务器模式不再返回无法抵达的本机回调链接。新增 `GET /v1/chatgpt/setup` 只返回 `login_method: local|ssh`，保留旧账号 DTO；配套 Rust 与 Admin 需更新后才展示指导。API/worker 必须同时更新，旧进程写凭据文件会丢弃它不认识的交接字段，导致交接安全失败。无需数据库迁移；本机凭据不经过浏览器、命令参数或日志。

流程依据：[官方自托管 VM 说明](https://developers.openai.com/siwc/token-sharing-open-source/self-hosted-vms)。真实账号授权由账号持有人在官方页面完成，合成测试不代表真实账号或套餐已验收。

## 接口

除 `/healthz` 外，业务接口使用 `Authorization: Bearer <TSZ_AGENT_API_TOKEN>`。

| Method / Path | 作用 |
|---|---|
| `POST /v1/runs` | 带 UUID `Idempotency-Key` 创建委托，返回 202 |
| `GET /v1/runs/{id}` | 查询状态、最终结果和已知用量 |
| `GET /v1/runs/{id}/model-metrics` | 查询模型缓存命中率、调用耗时及逐次调用明细 |
| `GET /v1/model-calls` | 分页查询模型调用账本与筛选汇总，供业务后端超管接口使用 |
| `GET /v1/model-costs` | 分页账本及逐次人民币预估费用、价格快照和未知数量 |
| `GET /v1/model-costs/overview` | 累计、北京时间今日/本周/本月预估费用及回执覆盖量 |
| `POST /v1/runs/{id}/cancel` | 取消未终结任务；迟到结果无法覆盖取消状态 |
| `POST /v1/review-events` | 接收权威审核、修改、退回及撤销事件 |

创建请求：

```json
{"contract_version":1,"external_request_id":"00000000-0000-0000-0000-000000000001","capability":"vocabulary_mcq_zh_en"}
```

详见 [对接约定](docs/integration.md)、[Agent OpenAPI](docs/openapi.json) 和 [来源契约校验](docs/tsz-input.schema.json)。后者由 Agent 输入模型导出；Rust 接口的权威定义仍是 tsz-rust 自己导出的 OpenAPI。

## 命题与经验

- 每个任务对应一个词义。Rust 先按有效发布、词性和等级范围筛选，以基本词形拼写及中文释义的字面相似度排序，再复核并返回最多 40 个不同词条。相似度仅用于召回，不证明语义相近或答案错误。
- 每个任务最多使用两批候选。程序过滤后不足三个，或模型认为首批不能成题时，可以补查一次；模型补查须至少保留重新生成和复查的两次调用额度，新候选优先、单次模型池最多 40 项。没有新候选、仍不能成题或已用过补查时返回 `insufficient_candidates`，不无限循环或调用模型凑数。
- 生成与语义复查使用不同指令；复查阶段不读取生成者的自评。原释义不改写，题干修改单独作为建议返回。
- 模型只能选择候选引用；服务器组装选项和答案位置。候选 ID 冲突、同词变体、已知答案重复、错误词性/等级、非教学条目会被拒绝。语义唯一性仍需人工审核。
- 生成前及返回结果前核对来源与授权。V1 采用严格发布版本匹配，音频更新导致发布版本变化也会阻止旧结果；语义指纹自动豁免尚未启用。
- PostgreSQL 保存步骤快照，复查失败可复用已生成草稿。租约令牌和终态检查阻止过期 worker 写入。API/worker 可以独立重启。
- 审核事件不可变；相同事件重复投递去重，旧修订不能覆盖新修订。数据库先筛选有效案例的题型、词性、等级和英美档位，再按同词义优先、最近更新时间及稳定 ID 排序，最多返回 12 条供来源复核，最终选取最多 4 条。不会先被全局最近 200 条截断；每次生成前检索一次，撤销或来源过期的案例不再使用。
- 原始事件属于 tsz-rust；Agent 只维护派生案例。不自动推广全局规则，不训练模型参数，不直接批准正式题目。当前命题规则由仓库中的版本化提示词维护。
- DeepSeek 使用供应商原生 `max_tokens` 字段；每一次请求（包括 JSON 修复重试）按剩余输出预算收紧上限。显式关闭思考模式。
- worker 在发送前向 `agent_model_calls` 预留调用次数与输出额度；超时、崩溃或缺少用量的回复不退还未知额度。`usage.requests` 表示预留的调用尝试，可能包含预留后尚未发送就中断的尝试；input/output tokens 仅为已知回执，费用未知保持 `null`。
- 已知用量按调用 ID 独立幂等累计，任务取消、租约移交或结果写入失败不会丢弃回执。未知消费保守占用预算，可能提前停止重试；不保证供应商计费恰好一次。
- 补查后的重新生成与复查共用原任务的调用、输出 token 和超时预算，不提高默认限额；结构修复重试或未知消费仍可能使任务以 `model_budget_exceeded` 终止。
- 模型统计逐次保存到调用账本，包含生成/复查阶段、响应/错误/取消状态及耗时，结构修复重试单独计数。缓存命中率按已知回执的 token 加权计算；供应商缺失或返回不一致的缓存字段时保留 `null`，不当作零命中。新查询接口不改变已有 `RunView.usage` 契约，详见对接约定中的统计口径。

## 智能词库 Super-Agent

`supervisor/runtime.py` 持久化版本化计划、板块状态和供应商回执。`workflow.py` 管理词库的执行顺序，`lexicon.py` 注册各板块的任务、输出结构和校验，`tools.py` 负责受限词典检索，`gateway.py` 发送有界的单次模型请求。旧版问答和命题沿用各自的协议。

显式执行 `uv run alembic upgrade head` 后启动 API。设置 `TSZ_AGENT_SUPERVISOR_ENABLED=true` 并提供 `DEEPSEEK_API_KEY`，Rust 通过现有服务凭据查询 `GET /v2/lexicon/capability`。有道、牛津、韦氏和剑桥各有独立的实时查询与正文解析代码。网页查询未取得资料时，可设置 `TSZ_AGENT_DICTIONARY_SEARCH_KEY` 从 Brave Search 获取摘要。模型地址默认 DeepSeek，隔离验收可将 `TSZ_AGENT_SUPERVISOR_MODEL_URL` 指向本机兼容服务并使用专属模拟凭据。运行数据归 Agent 独立数据库。

取得自动访问授权后，可在 Agent 环境中设置 `TSZ_AGENT_YOUDAO_PUBLIC_LOOKUP_ENABLED=true`。此入口遵循 `dict.youdao.com` 的 robots 规则，从公开词条提取词性、英美音标和词形。关闭直查且未取得搜索摘要时，有道显示「未配置」。直查遇到拒绝访问或限流时，Agent 停止直查并记录来源状态。[有道词典服务条款](https://c.youdao.com/dict/law/youdao_dict_service.html)

牛津和剑桥从各自主词条提取词性及英美音标。剑桥优先读取主词条列出的词形，并从独立词形页补充有明确词头对应关系的动词变形。韦氏的读音标记以原站记法展示，并保留词条列出的变形。站点拒绝访问时记录该来源的访问状态。

取得韦氏对本应用自动查询和使用返回资料的授权后，在 Agent 的私有配置中设置 `TSZ_AGENT_MERRIAM_WEBSTER_API_KEY` 并重启 API。韦氏随后改用官方 Collegiate API，只取匹配词条的词性、原站读音标记及词条列出的变形。未配置时沿用网页查询。API 失效或限流会显示该来源不可用。授权与品牌展示要求见[韦氏 API 条款](https://dictionaryapi.com/info/terms-of-service)及[官方 FAQ](https://dictionaryapi.com/info/frequently-asked-questions)。

`POST /v2/lexicon/advance` 只接受 Rust 的服务身份。每次推进一个板块，同时返回此前的结果、来源和进度。重复请求使用同一 run ID 和快照。供应商结果未知时不重发，单板块显式重生成使用新 run ID。新链路不依赖旧命题 worker。迁移 `0008_supervisor` 含执行回执后会拒绝降级。单板块词形和语法支持[候选复用与强制刷新](docs/features/lexicon-candidate-reuse/README.md)。兼容发布顺序为 Agent 迁移和服务、Rust、Admin。

## 验证

```sh
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pytest -q
uv run python -m tsz_agent.export_openapi --check
uv build
```

数据库测试要求 `TEST_DATABASE_URL` 指向 **本机独立的 `tsz_agent_test` 数据库**。未设置会明确跳过；连接其他名称或非 loopback 地址会拒绝。先在该数据库执行迁移。测试会清空 Agent 自己的测试表，绝不可传业务数据库。

质量评测输入按 `evaluate.Suite` 格式保存：冻结目标与候选，独立标注禁止选项/是否应提出修订。评测样本不作为提示示例。默认只检查样本结构：

```sh
uv run python -m tsz_agent.evaluate --suite evals/example.json
```

配置真实 API Key 并明确决定付费试跑后加 `--live`。开发样例不是人类教研金标，评测输出不能替代人工审核。

智能词库释义使用独立的 [回归样本](evals/lexicon_definitions.json)。默认离线回放历史候选，输出实际正文、词义索引差异与每条词义的人工审核标准：

```sh
uv run python evals/lexicon_definitions.py
```

取得真实模型调用授权后加 `--live`，每个选中的样本调用一次 DeepSeek（不指定 `--case` 时运行全部样本），使用当前代码的释义提示词、实时词典参考与输出校验器。评估不写入词库或共享候选缓存。缺失、多出或重复的词义索引会标出；新候选正文需按 `criterion` 人工复核，`baseline_verdict` 只描述对应的历史产出。等级、方式和语法绑定尚无生成候选，未纳入本套正文回归。

## 部署

`Dockerfile` 构建同一镜像，API 默认监听 8390；worker 使用 `python -m tsz_agent.worker`。`deploy/compose.yaml` 将 API 绑定在宿主 loopback，数据库和 tsz-rust 的容器可达地址必须显式配置。容器中的 localhost 指向自身，不是宿主。

镜像构建与迁移分别执行，使用不可变镜像标签。

升级到迁移 `0002` 前停止旧 worker，迁移后再启动新 worker，避免混用旧的预算记账方式。旧 `mcq_zh_en_v1` 步骤快照不会继续调用模型，业务侧需建立新委托。`0002` 的回退在调用账本非空时会拒绝执行，不能为回退删除真实调用回执。

Agent 使用独立数据库和账号，不共享 tsz 业务表权限。接入后，main 的推送 CI 成功会触发测试服自动发布。配置、验收和失败恢复见 [Agent 测试服自动发布](deploy/README.md)。

模型统计需要显式执行迁移 `0003`。更新时停止 API/worker，执行 `alembic upgrade head` 后启动新版；启动过程不会自动迁移。历史调用的统计保持未知，不推算耗时或缓存量。已有统计数据时 `0003` 会拒绝直接回退，需先保全观测记录。

费用预估需要显式迁移 `0004`。新调用保存当时的官方人民币单价和价格版本，按真实 token 用 Decimal 计算；不是供应商实际账单，旧调用没有价格快照时仍未知。首页仅超管可见，展示累计、今日、本周和本月，并标明未计价记录。当前计价依据覆盖 2026-10-28 至 2027-01-01（不含）；到期前需核实价格及下一年日历再更新，超出覆盖范围不猜价格。价格快照或预估金额非空时拒绝直接回退迁移。详见 [费用口径与验证](docs/features/model-cost-overview/README.md)。

检索优化没有新增迁移或 wire 字段。工作流版本为 `mcq_zh_en_v3`，检查点额外保存检索批次和排除引用；发布前应让旧 worker 完成已有任务。带 `v1`/`v2` 检查点的未完成任务不会被新版继续执行，返回 `workflow_version_changed`，由业务侧建立新委托。新旧 Rust/Agent 在请求响应结构上兼容，但只有新版 Rust 提供候选相似度排序。

词库助手调用记账需要显式迁移 `0007`：`agent_model_calls` 新增用途和模型字段，助手调用的 `run_id` 为空。问答、词形候选发送前预留、结束或取消时补回执；已知用量保留，未知费用不作零。旧消费者仍收到命题账本原有形状；携带 `x-tsz-ledger-version: 2` 时可查助手明细、按用途筛选并取得用途费用汇总。服务调用存在时 `0007` 拒绝直接降级，不能删除真实回执以回退。

助手能力通过 `x-tsz-assistant-version: 2` 协商。新 Rust 按能力传 `tools`（含 `find_entries`、`check_draft`），未传时保留原四工具；发布顺序为 Agent 显式迁移并更新 → Rust → Admin。规则唯一维护在 `src/tsz_agent/rules/lexicon_filling.md`（`lexicon-filling-v3`），问答与候选共用，规则文件随 wheel 打包。旧 Agent 不接受迁移 0007；存在服务账目后不能仅换回旧二进制。
