# Engineering Workflow · 0.1.0 Draft / Preview

包内包含工程标准、模板和两个只读 Python 3.11+ 标准库脚本。直接读取 [Skill 入口](SKILL.md) 即可执行协议。工作树内的 Agent 优先共享同一个 `.agents/skills/engineering-workflow/`。按需将[项目入口片段](assets/project-agents.md)和已有 AGENTS.md 人工合并，先核对冲突并取得写入授权。

## 可直接交给 Agent 的请求

安装包提供文件，客户端初始能力清单提供发现证据。要在普通任务中主动执行治理，请在授权后把[项目入口片段](assets/project-agents.md)合并到该工作树适用的 AGENTS.md，保留现有项目规则并检查冲突。用新会话接手一个普通里程碑，观察它是否主动检查版本交付、按角色派工并在缺少证据时保留待办。脚本校验通过仅说明记录相符。

| 执行者与动作 | 用户可以这样说 |
| --- | --- |
| Codex 统筹开工 | 作为 Orchestrator，先判断这个模块的阶段，核对当前工作树的能力和授权。把最小功能、质量底线、验收与停止条件写进契约，再派工。 |
| Cursor 接手实现 | 作为 Implementer 读取已批准的契约，只实现本轮接口。用约定输入跑通后提供候选 Diff、实际输出及未执行项，到交接点停止。 |
| 独立审查 | 对照契约从基线读取真实 Diff，独立核对测试证据。逐项给出可复现的问题、关联要求和根因假设，标出未来建议。 |
| 统筹派修 | 给当前两个阻断派同一轮定向修复，记录修前基线和根因簇。请 Reviewer 只复核修复及直接受影响接口。 |
| 两轮未收敛 | 停止修补，保留两轮证据。请复查状态所有权及外部条件，用最小试验比较替代路线，把需我决定的部分列出来。 |
| 新 Codex 会话恢复 | 从当前工作树的契约、检查点和上轮证据恢复，核对实际变更、审查范围及剩余预算，从上次停下的位置继续。 |
| 补齐必要 Skill | 核对本工作树和用户级同名包，从指定可信 GitHub Release 查找锁定版本、清单和 ZIP。校验大小与 SHA-256、检查本地改动、预览安装并按授权复用已有分发工具。缺少指定资产时报告缺口。 |
| 达标即停 | 请核对所有必需验收、外部决策、阻断与暂缓事项，附实际证据并结束本次任务。 |

各客户端通过共享文件和用户转交的报告交接。角色可以由不同产品或人承担。这个版本提供本地候选包，云端安装须以指定 Release 实际列出的资产为准。

## 任务记录和恢复

短任务使用一页 Markdown 并引用已有测试及问题记录。需要机器检查时，把包内两份 JSON 模板复制到项目已有任务目录，保留契约、当前状态及前一检查点，旁边存放证据和 Backlog。可沿用工程自己的编号和布局。每次状态转换追加事件，归档上一份快照；并行交接前核对序号及实际 Git 候选。每个强制约束、硬件前提和必要外部验证都应映射到可核对的验收 ID。必需而未决定的事项登记为开放 DECISION_REQUIRED。

脚本路径相对于本包。以下命令由执行 Agent 在隔离或授权环境中运行：

```text
python -I -B scripts/validate_state.py contract.json state.json
python -I -B scripts/validate_state.py contract.json state.json --previous prior-state.json --previous-contract prior-contract.json
python -I -B scripts/preflight.py readiness.json --project . --visible-skills <额外可见的用户级或父级根目录>
```

状态 JSON 沿用 [W01 状态字段](assets/task-state.json)。问题项使用 id、classification、status（OPEN、IN_REPAIR、CLOSED 或 QUEUED）、requirement、evidence、reason、hypothesis、cluster、round_ids 和 reopen_if。修复轮次使用 id、clusters、baseline、change、verification、incremental_review，实际修改消耗一轮。最后一轮正在验证时可标注 outcome 为 PENDING；复核完成后补齐结果并更新问题。审批修订在 amendments 追加 version、reason、impact、approval。旧契约版本发生变化时同时提供旧契约文件。新增的 issue ID 可以指向已有 cluster，任务和根因账本连续累计。

一次静态 PASS 只说明当前记录相符；比较检查点时还核查事件衔接、账本继承与修订记录。证据字段定位实际材料，真实性、根因等价、Git 权限和独立性由执行者核实。退出码 0 表示所检查记录一致，1 表示失败，2 表示材料不足或无法执行。BLOCKED / REASSESSMENT_REQUIRED 的一致记录可以得到 PASS，此时允许的下一动作分别是等待解除条件或准备复审。

## 角色预检

由 Agent 按[角色部署协议](references/ROLE_SKILL_DEPLOYMENT.md)填写 readiness.json。如下为人工 Owner 的最小形状，实际使用时替换示例证据。

```json
{"task_id":"T1","role":"Engineer / Owner","session":"owner-session","capabilities":{"authority":{"result":"PASS","evidence":"授权记录 #1"},"acceptance":{"result":"PASS","evidence":"验收决策 #2"}},"skills":[]}
```

Orchestrator 核对 workflow、git、domain、coordination；Implementer 核对 contract、domain、standards、tools；Reviewer 核对 contract、scope、independence、budget。将额外必需能力加入 capabilities；不适用的 git 或 domain 可填 N/A 并写 reason。当前没有发布 agent-code-review，Reviewer 使用正式规范和只读工具核实真实 Diff。

在 skills 列出契约要求的包。每项填写 name、version、archive（本地已取得的可信 ZIP）、sha256（独立核对的可信摘要）、required_levels（至少 INSTALLED）。脚本比较实际安装的全部文件、版本与归档，并列出指定的所有可见作用域。参数可重复；切换 worktree 后指定新的实际根目录及可见根。遇同名多来源时先报告所有候选及版本，查明解析来源后再继续。预检识别本系统发行包使用的简单 YAML 元数据布局。

DISCOVERED、INVOKED、FUNCTIONALLY_VERIFIED 分别在 evidence 的同名键下记录 result、reference、session、path（实际包目录）、version；reference 指向本次客户端能力清单、调用记录或指定路径的输入/预期/实测结果。预检只对照已提交的记录；CLI 探针、直接阅读、原生会话证据各自标明路径。预检不推断模型内部状态，也不建立跨 Agent 连接。
