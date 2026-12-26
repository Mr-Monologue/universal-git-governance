---
name: engineering-workflow
description: 按工程任务契约启动、分工、审查、定向修复、架构复审和交接。当用户要求推进工程任务、统筹 Agent、恢复已有任务或判断是否可以验收时使用。
metadata:
  version: "0.1.3"
  status: "draft"
---

# 工程工作流

工程打开、START、RESUME、角色交接、COMPLETE 或任务切换时，**先从当前项目根运行本包只读 `scripts/preflight.py`**。读取当前任务的角色就绪记录，按[部署协议](references/ROLE_SKILL_DEPLOYMENT.md)选用对应事件。根据实测结果决定继续、保留冻结、安排 Implementer 执行获准操作或请 Owner 决定；具体参数见 [README](README.md)。将必要的版本准入结果带入当次任务，随后再处理功能。

开工、恢复及切换任务前先执行[任务分支准入](references/TASK_CONTRACT.md)，记录实际分支、任务基线和集成目标；验收时核实该目标上的交付证据。

先确定当前模块、阶段 S0–S4、本人角色和用户授权。根据[阶段标准](references/ENGINEERING_WORKFLOW_STANDARD.md)写下当前必须跑通的功能及必要保护。以下动作用自然语言触发，执行者按需运行本包中的脚本。

每次交回先按[任务契约](references/TASK_CONTRACT.md)轻量核对节点、实际 Diff、功能与质量证据、制品来源及交付状态。按风险确定 R0–R3。先查强制要求和危险测试前提，普通 Commit 或 HEX 交付不触发全面审查。已知原因直接派修。

拟订契约时，若改变跨模块权责或共享状态语义，沿项目设计记录确认决策方与一个边界反例，可按需用 software-architecture。模块内部生命周期和异步行为可选读 embedded-c-module 设计手记。交接时只传递受影响的约定与证据，核实实际偏离。普通局部修改沿用既有流程，无需额外 Skill 或审批。

1. **START**　按[任务契约](references/TASK_CONTRACT.md)让目标、范围内外、正式约束、验收 ID、验证方法、权限、修复预算和停止点可见。短任务填写[单页契约](assets/task-contract.md)。跨模块或跨会话时复制[契约](assets/task-contract.json)和[状态](assets/task-state.json)，用实际姓名、基线及授权替换示例值。执行[角色就绪检查](references/ROLE_SKILL_DEPLOYMENT.md)，确认当前工作树和会话能取得所需能力，先处理影响本次动作的缺口。
2. **DELEGATE**　Orchestrator 给 Implementer 一段可单独执行的任务说明，带上契约版本、阶段、当前节点、本轮功能、允许修改的范围、质量底线、实际验收步骤、范围外事项及停止位置。Implementer 先跑通最小链路，再报告候选 Diff、实测输入输出和未执行项。完成有意义节点后按授权保存 Feature Commit；阶段提交不是验收声明。
3. **REVIEW**　仅在契约要求独立审查时进入。Reviewer 从实际基线取得 Diff，独立核对契约、相关接口及验证原件，提出可复现的问题。按[角色协议](references/AGENT_ROLE_PROTOCOL.md)写问题 ID、证据、要求、根因假设、分类依据、状态、轮次及重开条件。Orchestrator 确认 BLOCKING、DEFERRED、SUGGESTION 或 DECISION_REQUIRED。无需独立审查时记录 NOT_REQUIRED 及理由，不冒充 PASS。延后问题按根因查重并存入[队列](assets/backlog.md)。验收边界的改变交 Owner 批准。状态工具只做记录一致性检查，语义审查由具备相应能力的 Reviewer 承担。调用 agent-code-review 前明确触发来源、目标、输入 SHA、等级、时点、范围、证据和停止条件。
4. **REPAIR**　给已确认的阻断问题派发定向修复，注明任务和根因簇剩余额度、修前基线和预期验证。根因明确的验证失败直接进入定向修复，不默认启动独立审查。落地修改时登记轮次、问题及根因，多个问题同批只记一轮。补实改、验证、增量复审及遗留阻断。已有完整审查后只核对新增 Diff、原问题、直接受影响行为及有证据的回归。新 Commit 或新节点不重置预算。
5. **REASSESS**　同根因两轮未收敛、任务预算耗尽仍有阻断，或关键假设已被推翻时，停止局部修改并记录 REASSESSMENT_REQUIRED。按[收敛协议](references/CONVERGENCE_PROTOCOL.md)填写[架构复审报告](assets/architecture-reassessment.md)。对照各轮证据检查算法、接口、状态所有权、并发和外部条件，列出可保留成果、替代路线及最小试验。重大调整等待授权。
6. **COMPLETE / RESUME**　完成前逐项核对当前候选的必需验证、质量底线、独立证据、外部决策及开放阻断。节点完成不等于全任务 ACCEPTED。必需项 FAIL、NOT RUN 或规定审查未通过时禁止验收。对结构化记录运行验证器，附证据定位、暂缓项及剩余预算，符合契约即停止。恢复时对照契约、当前节点、候选 SHA、相邻检查点、实际工作树、Diff 与证据，继承根因和任务账本。候选变化后重验受影响项；证据复用须写明依据。缺少硬件或授权时记录 BLOCKED 或 DECISION_REQUIRED。

[使用示例、预检输入和 Agent 内部入口](README.md)

**主动版本交付检查点**　在 START、Implementer 功能交接、里程碑达成、结束或任务切换、RESUME 时，主动执行[契约的 Git 交付约定](references/TASK_CONTRACT.md)。识别本次源码的未暂存、暂存、未跟踪和已提交部分；按约定查询实际远端及版本证据。Orchestrator 发现缺口时派给契约指定的执行者，默认 Implementer。写操作逐项核对授权，保留无关文件与日志；版本条件未齐时报告“功能通过，交付待办”并给出下一步。
