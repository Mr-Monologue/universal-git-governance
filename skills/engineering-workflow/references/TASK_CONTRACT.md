# 任务契约与状态协议

## 开工前冻结完成边界

契约由 Orchestrator 起草，由有权决定目标的 Owner 或其授权人确认。写明稳定任务 ID、契约版本、模块和阶段、目标、范围内外、强制约束、可观察的验收条件、实际验证方法与环境、角色、修复与复审预算、完成与停止条件、授权动作。每个验收条件分配 ID，关联执行方法、判定依据和证据位置。硬件前提、独立审查、Git 授权按实际任务分别明确。

普通短任务可在一个 Markdown 条目中合并这些字段，直接附上测试记录、问题与轮次。跨模块或跨会话时使用 JSON 契约与状态快照。两种形式遵循相同退出条件。未声明开发节点时，整项任务视为单一隐含节点，短任务不必拆分。项目正式规范和强制安全条件优先；发现遗漏时先停止受影响工作，记录旧版、新要求、原因、影响、授权人及授权依据，批准后升版。Reviewer 只能提议修订。预算按[收敛协议](CONVERGENCE_PROTOCOL.md)继承。

## 任务、节点、验证轮次与集成

| 概念 | 定义 | Git 行为 |
|---|---|---|
| 独立功能任务 | 有一个可独立验收、可独立集成和回退的目标 | 通常从可信 develop 派生独立 Feature |
| 开发节点 | 同一功能中有意义的实现、修复或可重复交付的阶段性节点 | 留在当前 Feature，允许一个或多个正常 Commit |
| 验证轮次 | 对指定候选执行约定的功能或质量验证 | 绑定实际 Commit SHA、制品及证据；不要求每次测试都创建空 Commit |
| 集成节点 | 整个任务满足必需条件后进入约定目标 | 按授权合并 Feature 至 develop 并核实目标版本 |

一个任务允许包含多个开发节点；一个开发节点可以创建多个有意义的 Commit。节点不是独立 Feature，节点完成也不等于任务 `ACCEPTED`。仅当出现新的可独立验收、值得单独回退的功能时才划分新任务。

结构化契约可用可选字段 `nodes` 声明节点计划。每项至少包含 `id` 与局部 `goal`，并可写 `depends_on`、`paths`、`advance_when` 和本节点适用的验收 ID。依赖必须指向已声明节点且不能成环。状态用 `current_node`、`nodes[]`（`status` 为 PENDING / IN_PROGRESS / BLOCKED / COMPLETED / SKIPPED，以及候选、证据或跳过原因）、`commits[]` 和 `todos[]` 记录进度。恢复时沿用这些字段、原冻结摘要和剩余预算，不重新初始化任务。

## 节点交付核对与审查准入

**每次交回都做轻量核对。** Orchestrator 对照契约、角色和节点，确认实际 Feature、基线、候选 SHA、变更路径与 Diff 摘要。核对索引及尚未纳入的改动、远端包含关系和授权待办。查看实际构建、功能和适用的格式、Doxygen、静态检查记录，追到命令、工具版本、范围及候选。交回结论写明缺项、风险信号、实验前提、下一动作与停止点。此核对不消耗完整审查额度。提交、交付 HEX、常规测试通过或合并动作本身都不触发代码审查。

开工按实际风险选择以下范围。普通低风险任务可显式选 R0。组织、项目、合同与 Owner 的强制要求优先。超范围 Diff、接口或保护变化时暂停受影响的动作，记录依据与影响，按获准范围升级或申请契约修订。脚本只能检查已声明的触发条件。

| 等级 | 适用目标与处理 | 可选 `review.triggers` 中各项要求的最低等级 |
| --- | --- | --- |
| R0 | 客观验证足够，完成轻量核对即可 | 无强制触发 |
| R1 | 根因不明时先限定问题，查函数与直接调用链 | `unknown_cause`、`mandatory`、`hazardous_test` |
| R2 | 关键接口、驱动、算法或重要行为变化，查本任务 Diff、受影响的接口与依赖 | `key_interface` |
| R3 | 完整审查约定模块或系统，保留专项安全要求 | `major_architecture`、`critical_protection`、`major_concurrency`、`major_resources` |

- 契约 `review` 填 `level` 和非空 `reason`。可选 `required` 在 R0 为 false，其他级别为 true。需要独立审查时填 `scope` 字符串列表，`timing` 默认 `after_validation`。危险测试必须声明 `hazardous_test` 并选择 `before_test`。多个触发取最高要求。缺少整个 `review` 的 RC.4 旧契约仍经 REVIEWING，预算大于零时必须有完整审查记录。
- R0 在状态填 `review_disposition.status = NOT_REQUIRED` 及 `reason`。R1–R3 的记录填写实际 `level`、`timing`、覆盖约定范围的 `scope`、`revision`（当前提交完整 SHA）、`reviewer`（契约指定人）、`independent`、`evidence` 和 `status`（PASS、FAIL 或 NOT_RUN）。仅独立审查 PASS 且有报告定位才能收口。显式分级（含 R0）或多节点、阶段提交记录收口时，`candidate` 必须为完整提交 SHA，不能用 HEAD 或分支名。验证项另用 `revision` 或有依据的复用记录绑定候选。
- 危险测试前在 FUNCTION_VALIDATION 运行状态验证器并加 `--before-hazardous-test`。缺少已通过的前置审查、必要制品记录或仍有阻断与待决事项，禁止开展危险测试。普通快照 PASS 不授予实验权限。工程师还须核实实际审查时间、保护、硬件条件与实验授权。收口时通过 REVIEWING 核对该候选原报告，不要求再审一次。
- 编译、格式、文档或测试已定位的错误直接派修。验证失败且原因不明时明确分析目标再选择 R1 或 R2。工具未运行、覆盖不明或必需检查失败均保留真实结果，不允许验收。自动检查通过不能证明逻辑、注释语义或所有手写函数均已覆盖。

## 构建制品交接

交付 HEX、ELF 等制品时，在契约 `required_artifacts` 列出必需的相对路径。状态 `artifacts` 为本候选的记录列表，每项写入以下证据。无制品任务可省略两字段。

| 字段 | 核对依据 |
| --- | --- |
| `path`、`sha256` | 构建目录相对路径、实际字节的小写 SHA-256，必要时附版本标识 |
| `branch`、`revision`、`source_matches_commit` | Feature、完整提交 SHA、构建输入与该提交一致的核对结论。确认工作树、生成输入和未提交变更的影响 |
| `toolchain`、`configuration`、`command`、`build`、`evidence` | 环境与工具链版本、有效配置、实际命令、构建结果和原始日志位置 |
| 已烧录时的 `flash` | `sha256`、`result`、`verify`、`test` 和 `evidence`，结果用 PASS / FAIL / NOT RUN。把契约必需的烧录、Verify、实测另列为验收 ID |

在交接现场向验证器传 `--artifact-root` 和批准的构建目录做只读字节核对。默认快照检查只核记录。缺件、来源不清、存在未纳入候选的构建输入、构建未通过或提交不符，先补证、保存对应版本或从候选重建。摘要只能确认字节一致。常规交付不做反汇编或全源码审查。有具体优化、链接布局、指令时序或二进制异常证据时才做对应的专项分析。

## 状态与转换

### Git 交付约定

**任务分支准入。** START、RESUME 和任务切换时先做只读检查。契约写明任务 ID、唯一任务分支、经批准的集成分支和派生基线 SHA。用 `git rev-parse --show-toplevel`、`git branch --show-current`、`git status --short --branch --untracked-files=all` 核对实际位置和未交付文件。按记录的基线运行 `git log --oneline BASE..HEAD` 与 `git diff --name-status BASE HEAD`，核对每项均属本任务。新任务通常从选定的 develop 提交开始。若当前为上一任务的 Feature、已承载其他里程碑，或上次任务仍待集成，停止在该分支追加开发。报告原任务交付状态，提出从集成基线另开短期分支的方案；由 Owner 授权建分支或记录有边界的例外。恢复同一任务时允许沿用原分支。

**集成交付。** 契约分别写明本次停止在本地提交、指定 Feature 交付、集成到 develop 或晋升固定 release 的哪一步。里程碑及关闭时核对已验收候选、约定目标 ref 与集成证据。有远端要求时先查实际远端 ref。普通合并用 `git merge-base --is-ancestor CANDIDATE TARGET` 核实；Squash 合并需定位具体集成提交，以其父提交、实际差异和任务范围核对内容，并验证该集成提交已在目标上。仅完成 Feature Push 时如实保留“集成交付待办”。目标、内容或授权缺失时，记录责任人及下一动作，等待对应授权。既有状态验证器可核对 Feature 交付记录；目标集成由 Orchestrator 以上述 Git 证据另行核实。

开工时区分无版本交付的实验、仅本地提交、指定远端 Feature 交付。短契约可用一行写清分支、远端、任务路径、交付节点、执行/验证角色、逐项授权及证据。Owner 可一次授予本任务的 stage、commit、push 中的指定动作；有效范围内直接派工。缺少 Push 授权时保留本地提交，等待 Owner 决定。Merge、main 晋升、Tag、Release 和历史改写仍各自单独授权。

结构化契约使用可选的 `git_delivery`。旧契约缺少此字段或值为 null 时沿用原有退出条件。有版本要求时按下例填写，`paths` 列出本次应交付的仓库相对文件（含新增、删除和重命名前后路径）。在原有 authorization.allowed / prohibited 中用精确动作名 stage、commit、push 登记 Owner 的授权和禁令，reference 定位原始授权。禁令优先。执行者负责将人类授权与项目限制准确映射到动作名，有歧义先暂停。缺少 Push 授权的远端交付要求也可记录。

```json
{
  "authorization":{"reference":"Owner 对本任务的授权记录","allowed":["stage","commit","push"],"prohibited":[]},
  "git_delivery":{"mode":"remote","branch":"feature/count","remote":"origin","paths":["src/count.c"],"executor":"implementer","verifier":"reviewer"}
}
```

本地提交使用 `mode: local`、`remote: null`。在开工、实现者交回功能、里程碑、结束或切换、恢复会话时均核对指定工作树。用 `git status --short --untracked-files=all`、工作树 Diff、整个暂存区 Diff、基线到候选的路径和提交记录区分任务内外成果。ahead/behind 仅描述提交。保留其他任务文件及日志，已有无关暂存项时暂停提交并协调索引。按可验证里程碑提交。

在 ACCEPTED 前，状态中的 `git_delivery` 记录实查结果。示例结构如下，SHA 占位符须换为完整真实值。逐项 `verification[].revision` 与 `candidate` 均指向交付提交；如测试先于提交，验证被测内容与该提交一致或在该版本复测。核对基线到提交的实际文件以及剩余任务内改动。对约定的远端和分支查询实时 ref（如 `git ls-remote --heads`），必要时取得对应对象，以相等或 `git merge-base --is-ancestor` 的成功结果证明包含关系。记录所查 tip、包含的提交和查询证据。若远端已经包含该版本，保存实查结果即可。如确有 Push，须登记执行角色及授权。

```json
{
  "branch": "feature/count", "commit": "<提交 SHA>",
  "committed_paths": ["src/count.c"], "pending_paths": [],
  "scope_evidence": "基线到提交的路径及工作树、索引检查记录",
  "actions": [
    {"operation":"stage","role":"implementer","actor":"实现者姓名","evidence":"暂存清单"},
    {"operation":"commit","role":"implementer","actor":"实现者姓名","revision":"<提交 SHA>","evidence":"提交记录"},
    {"operation":"push","role":"implementer","actor":"实现者姓名","remote":"origin","branch":"feature/count","evidence":"指定 Feature 推送回执"}
  ],
  "verified_by": {"role":"reviewer","actor":"审查者姓名","evidence":"核查记录"},
  "remote": {"name":"origin","branch":"feature/count","tip":"<远端 SHA>","contains":"<提交 SHA>","evidence":"远端 ref 及祖先关系查询记录"}
}
```

功能通过但交付待办时保留功能 PASS 和当前检查点，交付未齐不得转 ACCEPTED。状态验证器仅比对契约和记录；现场查询和证据真实性由执行、验证角色负责。

### Commit First：普通 Feature 提交与最终验收

普通 Feature Commit 用于保存有意义的开发进度，不是验收声明。完成有效节点、阶段性实现、定向修复、候选制品或有意义的中止/交接时，按授权主动提交。允许尚未上板、编译失败、功能 `FAIL`、质量检查失败或验证 `NOT RUN` 的阶段性成果进入已授权 Feature，但必须如实记录，且不得突破强制项目政策、提交钩子或安全要求。没有实际变化不创建空 Commit。最终 `ACCEPTED` 与正常验收集成仍要求当前候选上全部必需功能、质量、安全和审查条件通过。

状态中的 `commits` 记录同一 Feature 上的阶段提交 SHA，可附节点 ID 和当时验证快照。候选 SHA 变化后，绑定旧候选的 `PASS` 证据默认失效；仅当记录 `reuse.basis`、`reuse.from_revision` 和当前候选时，才可沿用已证明不受影响的证据。

待办记录先填实际 branch 与已发生的 actions（可为空）；收口时补齐其余证据。actor 取自契约 roles 对应项，actions 汇总该候选各类操作及证据位置。无远端要求的任务省略远端证据。对于无版本交付的实验，仍在交接时说明工作树范围。

结构化远端交付门禁适用于仓库约定的 `feature/*`，特殊分支走相应的独立授权流程。记录完整的 git_baseline 提交 SHA；若提交与基线相同，其差异中不可能包含所声明的源码改动。

一次转换追加一条记录：序号、前后状态、执行者及角色、契约版本、理由及证据引用。初始状态 PLANNED。下表中的“受阻前状态”指已经保存的检查点。未列出的跳转应先提交决策，保留原记录。

| 从 | 到 | 条件与必要证据 |
|---|---|---|
| PLANNED | IMPLEMENTING | 契约已确认；记录 Git 基线、授权范围、实验前提和预算，并按[角色部署协议](ROLE_SKILL_DEPLOYMENT.md)核对本次必需能力 |
| IMPLEMENTING | FUNCTION_VALIDATION | 最小实现或设计产物可验证；标识候选 Diff 或产物版本和执行步骤 |
| FUNCTION_VALIDATION | QUALITY_CHECK | 功能验收项有当前候选的 PASS 证据；S0 可用契约约定的设计试验 |
| QUALITY_CHECK | REVIEWING | 契约要求独立审查，或沿用未声明 `review` 的 RC.4 路径；当前阶段强制规范、保护及适用测试均有证据 |
| QUALITY_CHECK | ACCEPTED | 仅当契约显式声明无需独立审查（R0）且理由已记录；全部必需验收 PASS，节点均完成或合法跳过，无开放阻断 |
| FUNCTION_VALIDATION、QUALITY_CHECK、REVIEWING | REPAIRING | 确认当前阻断、根因簇、候选修法和可用预算；根因明确的验证失败直接定向修复，不默认启动独立审查 |
| REPAIRING | FUNCTION_VALIDATION | 修改已落地，进入同轮验证；范围覆盖原问题及受影响接口，已有且仍适用的证据可引用 |
| REVIEWING | ACCEPTED | Orchestrator 核对全部验收 ID、约束和实际结果，所有 BLOCKING 已关闭，影响验收的决策已解决；按契约取得必要独立 Review，记录结论及停止依据。规定审查为 `NOT_RUN`、`FAIL` 或未执行时禁止验收 |
| 任一未完成状态 | BLOCKED | 缺环境、授权、硬件或可用修复预算；记录阻断、未执行项、恢复条件和受阻前状态 |
| 任一未完成状态 | DECISION_REQUIRED | 要求或路线不明确；列出选择、影响、决策责任人和待恢复状态 |
| 验证、质量检查、审查、修复或 BLOCKED | REASSESSMENT_REQUIRED | 两轮未收敛、关键假设已被推翻，或共享预算耗尽且需重审；引用根因簇及轮次证据 |
| REASSESSMENT_REQUIRED | DECISION_REQUIRED 或 BLOCKED | 提交架构复审报告及最小试验；等待路线批准或外部条件 |
| BLOCKED、DECISION_REQUIRED | 受阻前状态或 PLANNED | 提供解除阻断的证据或明确决定。回到 PLANNED 须记录修订授权；若回 S0，显式更新模块阶段。保留原账本 |
| ACCEPTED | REVIEWING | 仅限出现真实新证据或相关代码变化，记录重开的问题、授权范围与受影响验收项；沿用剩余预算，按增量范围复核 |

修复后的 FUNCTION_VALIDATION、QUALITY_CHECK、REVIEWING 均属于原轮次。进入 REVIEWING 时核对契约规定的审查及现有有效报告。只有 R3 或旧契约规定的完整审查占用完整审查额度，后续仅按影响增量复审。无需独立审查时记录 `review_disposition.status = NOT_REQUIRED` 及理由，不冒充 `PASS`。必要项 FAIL、NOT RUN 或未知时禁止进入 ACCEPTED。缺少硬件等外部条件时保留当前 Feature 和真实 BLOCKED 或未完成状态。已满足全部条目且没有阻断时停止。可选建议不启动新一轮开发。节点交回只更新节点进度和候选，不把全任务标为 ACCEPTED。

## 中断与恢复

持久记录至少包括任务 ID、契约版本、阶段、Git 基线和候选标识、状态、当前审查范围、验收项结果、证据、问题/根因、轮次、预算上限与余额，以及上次完成的动作和下一步。多节点任务同时保存当前节点、节点状态、候选提交、验证证据和待办。执行者在修改前记轮次，验证后补充结果；用递增序号与上次快照核对，防止旧会话覆盖新进展。新会话恢复节点进度和剩余预算，不因新 Commit、新节点或更换会话重置修复轮次或审查次数。

接手者读取契约、快照与最后事件，核对 Git 状态、候选 Diff、问题簇、轮次消耗和证据位置。若记录冲突、基线漂移或证据不可读取，暂停受影响工作并记录 BLOCKED；查明差异后只复核受影响项。恢复先前未完成的一轮，不能重新初始化 PLANNED、清空已用预算或重新审查全部未变代码。状态只记录证据的索引；真实性由实际执行和独立核查支持。
