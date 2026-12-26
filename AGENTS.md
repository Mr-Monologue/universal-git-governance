# Agent 工程入口

项目打开、任务开始/恢复、角色交接及完成/切换时，优先运行已部署 Workflow 的角色预检；部署版本支持生命周期事件时，按对应事件读取本项目锁、冻结和事务结果，再决定下一步。当前工作使用已批准的运行副本和工具摘要。

Engineering System 自身按 [Engineering Workflow](skills/engineering-workflow/SKILL.md) 管理任务。Orchestrator 在开工、恢复、切换任务时按[契约](standards/workflow/TASK_CONTRACT.md)核实任务 ID、实际分支、基线、目标及角色。Implementer 仅在准入通过和授权范围内执行，Reviewer 核实候选与测试版本，Owner 分别授权版本交付。里程碑记录 Feature、develop、release 各自的实交状态。

先检查仓库已有规范、工作区状态与用户当次授权。
设计方案、调整结构或增删规范时，先读[工程设计总纲](DESIGN.md)，按原因、方案、验证展开，并区分 MUST、SHOULD、MAY。
使用当前工作树根 `.agents/skills/` 内已安装的 engineering-workflow、git-governance 和 agent-code-review 分别管理任务、Git 交付和审查。项目初始化时使用 embedded-project-init，开发手写 C/H 示例时使用 embedded-c-module。开工时记录客户端的发现和调用证据；缺少安装或原生入口时，明确记录缺口，按下列仓库源码与规范开展已授权工作。
Git 操作先阅读并遵守 [Skill](git-governance/SKILL.md) 和
[完整参考规范](git-governance/references/GIT_GOVERNANCE.md)，不在此重复规则。

- 新资产按 Standard / Skill / Template / Tool 职责进入对应目录；Handbook 只记录经验证的实践。
- 不凭空宣称 Planned 组件已实现；保留 git-governance 唯一正式实现及安装路径。
- 提交说明使用中文，类型与 scope 可用英文；保留真实作者身份。
- 显式暂存授权范围文件，提交前审查暂存文件清单和差异，避免 git add -A 等无边界暂存。
- 本地编辑、Commit、Push、PR、Merge、Tag、Release 分别受权；任务结束不自动进入下一阶段。
- 不处理、发布或提交公司保密数据、访问密钥或私人资料。
- 规则冲突时以组织/用户明确授权和仓库强制策略优先，列出冲突并停止高风险动作。

本地验证命令与目录职责见 [README](README.md)。
