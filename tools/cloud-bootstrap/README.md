# Cloud Bootstrap v1

Agent 可用 Python 3.11+ 从 GitHub 指定发行版安装工程 Skill。执行前取得项目根、仓库、精确 Release Tag、所需 Skill 及版本、写入授权。项目级安装目录为 `.agents/skills/`。

| 受支持的 Pre-release | 可选 Skill |
| --- | --- |
| v3.1.0-rc.1 | git-governance 3.0.0 Stable、embedded-c-module 0.1.0 Preview、embedded-project-init 0.1.0 Preview |
| v3.1.0-rc.2 | 与 RC.1 同名的三个包，embedded-c-module 升为 0.1.1 Preview |
| v3.1.0-rc.3 | RC.2 三包，以及 engineering-workflow 0.1.0 Preview、agent-code-review 0.1.0 Preview |
| v3.1.0-rc.4 | RC.3 五包中仅 engineering-workflow 更新为 0.1.1 Preview |

RC.4 历史库存取自正式发行 Catalog，清单与 ZIP 取自公网留存原件。Owner 批准的源提交 `98cccf0aa99f6a0aae1a1f76de595560244f4863` 与 checksums.json SHA-256 `0a737e33b505f505e7178ccb3071dd7d6aec8035fbbbe6d086f64f0c13fb8c4b` 仅限该发行。新增的 software-architecture 不属于 RC.4，不得用其他发行补齐。

## 自然语言请求

> 请在这个项目中使用 Cloud Bootstrap，从 Engineering System 的 GitHub v3.1.0-rc.3 获取 engineering-workflow@0.1.0 和 git-governance@3.0.0。我授权将这两包安装到项目级目录。先核对可信来源并预览，再安全安装并报告包内容验证结果。遇到本地变更时保留并报告。

## Agent 执行入口

从经 Owner 批准的源码提交构建候选，输出到独立路径，保留 `.pyz` 和相邻 SHA-256 文件。RC.3 的公开资产是五个 Skill ZIP 和发行清单；017A 的 runner 与 Catalog 通过本任务的候选提交交付。

```text
python scripts/build_bootstrap.py --output dist/017a/cloud-bootstrap-v1.pyz
```

运行候选前，用独立可信的构建记录核对程序摘要。用已批准的固定提交与[可信 Catalog](../../catalog/bootstrap-v1.json) 的原始字节摘要核验安装输入。程序内置 Catalog 副本用于构建追溯，命令行使用 `--catalog-file` 指定已核验副本，或用 `--catalog-ref` 从明确的 40 位提交获取 Catalog。下例是 Agent 可在源码目录外执行的单行预览命令，替换路径和已批准的摘要。

```text
python -I -S -B cloud-bootstrap-v1.pyz --repository Mr-Monologue/universal-git-governance --catalog-file bootstrap-v1.json --catalog-sha256 <可信摘要> --tag v3.1.0-rc.3 --release-channel preview --skill engineering-workflow@0.1.0 --skill git-governance@3.0.0 --project "<项目根>"
```

预览会下载所选包，核对 Release 状态、真实清单、文件大小、摘要、ZIP 路径和逐文件库存。具备写入授权后追加 `--apply`。每包单独写入和验证，已有相同的受管安装可重复执行。本地内容发生修改或遇到未受管安装时先保留现场。批次中断后核对已安装包的回执和目标内容，处理报告中的冲突，再以相同固定输入重试。新版本的升级策略另行授权。

安装后按[项目部署入口](../../templates/workflow/project-deployment.md)检查适用的 AGENTS.md 与编辑器规则，在正确工作树的新会话分别验证原生发现和调用。离线测试以对应发行清单及公开 ZIP 原始字节驱动固定响应，`--fixture-dir` 的输出标记为 SIMULATED。公网下载与原生客户端使用分别记录证据。

## 项目版本锁与更新发现

已有项目可以直接向 Agent 提出以下请求。

- “盘点这个项目现有的 Skill 和安装收据，告诉我哪些文件有本地修改、哪些发行版本与现有文件相符。”
- “只为我选择的三个 Skill 预览 RC.2 版本锁，采用只提示更新策略。先给我看锁定内容。”Owner 明确批准后，再写入同一基线。
- “从可信仓库检查这些 Skill 有没有实际更新，并另外列出新出现的可选 Skill。保留当前安装和项目规则。”

Agent 使用同一个 Bootstrap 入口，每次提供项目根目录、可信仓库、本地 Catalog 文件及独立取得的批准摘要。项目动作使用 `--project-action`，默认只读。

| 动作 | 参数与结果 |
| --- | --- |
| `inventory` | 读取项目锁、安装树和收据，逐文件比对。遇到相同公开内容时列出全部匹配 Tag。可用 `--user-skills` 指定已知的用户级 Skill 目录，以核对同名目录是否实际存在。 |
| `lock` | 必须给出 `--tag`，每个批准项使用 `--skill 名称@精确版本`。预览返回拟写入的锁；显式写入授权对应 `--apply`。后续批准部分包重设基线时保留其他锁定项。 |
| `updates` | 按锁中的策略检查云端，结果独立于本地完整性。允许范围内的新包列入 `new_skills`，同版本摘要变化列入 `conflicts`，未纳入 Catalog 的 Tag 单列。网络或信任核验失败时查看 `cloud.status` 和原因。 |

例如，Agent 可以使用以下参数预览一次锁定，或使用相同的公共参数查询更新。

```text
--project-action lock --tag v3.1.0-rc.2 --skill embedded-c-module@0.1.1 --update-policy notify --allow-release-channel preview --allow-skill-channel preview --rule AGENTS.md
--project-action updates
```

版本控制应纳入项目批准的 `.agents/skills.lock.json`。Schema v1 保存仓库、每个 Skill 的版本、单包渠道、聚合 Tag、发行提交和 ZIP SHA-256，以及项目规则相对路径与更新策略。聚合渠道和单包渠道分别设置；新锁的默认策略 `fixed` 保持固定基线，`notify` 只查询。重复生成相同批准内容会得到相同字节。未知 Schema 或与固定发行记录不符的锁需要人工核对。

JSON 输出中，`local` 表示实际文件、收据及已有锁，`lock_action` 给出本次预览或写入结果，`cloud` 给出独立的查询状态。读取本地结果无须联网。运行时发现与调用需要客户端会话证据，本工具输出 `runtime_evidence` 标明检查边界。项目规则入口只核对文件存在；是否启用仍由客户端验证。

如果项目允许的聚合渠道出现尚无可信清单的公开发行，而已验证发行里没有更新，云端状态为 `UNKNOWN`。查看 `checked_releases` 和 `unverified_releases` 可以区分两组发行。渠道之外的公开 Tag 也可列出，项目不会据此改变已批准的版本。

## 受控升级、任务冻结与历史回滚

已有项目可以请 Agent：“先预览把 embedded-c-module 从 RC.1 的 0.1.0 升到 RC.2 的 0.1.1。给我看两端的 SHA、当前任务冻结、项目规则影响和恢复依据，等我批准这一份计划后再执行。”回滚时给出可信的历史 Tag 和精确版本，同样先预览，再批准。

Agent 沿用上文的仓库、项目、Catalog 和摘要参数。下表列出各动作额外需要的信息。

| 项目动作 | Agent 操作 |
| --- | --- |
| `lock` | 要启用受控策略，先以当前已安装且匹配的精确版本预览锁，提供 `--policy-file` 指向项目批准的策略 JSON。经授权后加 `--apply` 写锁。 |
| `freeze` | 任务启动时指定项目内现有的 `--task-contract`、`--task-state`。预览后显式 `--apply` 登记快照。新会话使用同一项目根，无参查询所有已登记任务的冻结状态。 |
| `upgrade`、`rollback` | 指定 `--tag` 和可重复的 `--skill 名称@精确版本`。默认预览；执行需 `--apply --approved-plan 摘要`。受控升级和历史回滚还须用 `--authorization` 记录 Owner 对该计划的批准依据。 |
| `operation-status`、`recover` | 查询当前操作、逐包结果和可恢复位置。先核对现场；需要执行恢复时，使用 `recover --apply --approved-plan 原计划摘要`。 |

受控策略示例为 `{"mode":"controlled","release_channels":["preview"],"skill_channels":["preview"]}`。原有 `fixed` 和 `notify` 项目继续沿用既有策略。使用 `preauthorized` 时，还要在 `grants` 中列明获准的 Skill、起止版本和摘要、目标发行 Tag、兼容性依据、批准记录及执行条件。预授权只适用于记录中的精确转换。策略文件和批准引用由 Owner 或其指定执行者提供。

显式启用执行策略会将锁写为 Schema v2，现有 Schema v1 仍可读取。每项预授权使用 `skill`、`from_version`、`from_sha256`、`to_version`、`to_sha256`、`release_tag`、`compatibility_evidence`、`authorization` 和 `condition`，当前执行条件为 `clean_managed`。Agent 应引用已核对的兼容验证记录和实际授权；程序检查字段、精确身份和当前状态，工程师判断兼容证据是否充分。

三个角色应在同一项目基线下工作。登记冻结后，Agent 从任务状态取得完成证据。任务中途确需例外时，使用 `--freeze-exception` 提供批准记录，覆盖受影响的任务、验证证据和客户端会话；随后将基线差异交接给各角色。遇到项目已声明或已识别的适配规则影响时，先核对计划，使用 `--approve-rule-impact` 表达对保留项目文件的明确批准。涉及规则的单独编辑应按项目既有授权执行。

例外记录使用 `tasks` 列出全部进行中的已登记任务，用 `authorization`、`evidence_impact` 和 `session_impact` 记录批准、需要复验的证据和需要重开的客户端会话。冻结保留原任务身份；例外执行后查询 `baseline_matches` 可见原基线与当前项目之间的差异。新会话应复用原契约和状态文件。

按单包顺序执行。若中断，先查看 `operation-status`，分别核对受管目录、收据、项目锁和操作记录。恢复依据是已核验的旧发行身份及资产。残留分发事务或无法与可信库存对应的现场需要人工核对；保留原文件和日志。多包操作应分别读取已成功、失败及未执行项，再决定恢复或重新预览。

## 项目 Preflight 与 RC.4 物料准备

项目使用经 Owner 独立批准的两项摘要定位本次部署。开发基线 017C 的运行器 SHA-256 为 `b31b10197e2a2cebd09220e05dd026bc0a34911b9cbd1ae8a761f7dc6b513570`，其 RC.1–RC.3 Catalog 为 `7aadcb2824befbba1672c7617a2f92e2fb77ca71bee01e453cae01c4e6f1b4ec`。RC.3 公开资产只有五个 ZIP 和清单。将 017C 运行器部署到历史项目时，应使用该提交的可复现构建及批准摘要。以后采用公开发布的独立运行器时，按如下顺序绑定新身份。

1. 冻结已验证的候选源码提交。清单所列 Skill ZIP 按该源树确定性构建；`packages.json` 保存各包版本、渠道、字节数、摘要及源提交。在 staging 阶段记录候选 SHA。正式晋升产生新提交时，以实际 release 提交重新生成和验收，不能搬用候选清单摘要。
2. 用清单原始字节摘要、提交及逐包文件库存扩展外置 `bootstrap-v1.json`，保留历史 Tag 的冻结记录。再构建独立运行器，将对应的已核验清单纳入运行资源。清单不引用自身、Catalog 或运行器的摘要。
3. 对全部所选发行 ZIP、清单、运行器、Catalog 及随资产交付的项目部署与迁移说明生成 `checksums.json`。由 Owner 在可信渠道独立发布或签名该文件的摘要，明确绑定仓库、版本、源提交；信任根置于这组下载资产之外。项目先核对批准记录，再核对各资产。新运行器或新 Catalog 单独取得批准，禁止静默自更新。
4. Agent 将经核验的运行器和 Catalog 放在项目 `.agents/bootstrap/`，采用[项目部署入口](../../templates/workflow/project-deployment.md)中的固定文件名。在 Windows 和 Linux 都可用独立 Python 解释器运行 `python -I -S -B <运行器路径> --help`。实际角色预检使用已安装 Workflow 的事件入口；独立项目无需 Engineering System 源码。

由 Agent 在已提交的候选上运行 `python scripts/stage_bootstrap_release.py --tag v3.1.0-rc.6 --output <新目录>` 可准备本地验收物料。此编号只用于综合候选演练，未创建发行。RC.5 维护范围检查点为 `76cdc3fd7d59215b633a42c47ae92f0178e0ea1a`，源码树 `5303e94fe1eb48074901dc5fa08436a7faad4621`。正式发布若另选编号须重新构建。公开发行需要另行核对最终提交、Tag、签名或独立批准记录、资产可下载性以及独立安装结果。
