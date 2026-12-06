# RC.3 项目部署入口

项目负责人可将下面这段交给部署 Agent，同时指定目标项目根目录。

> 请从 Mr-Monologue/universal-git-governance 的 GitHub Pre-release v3.1.0-rc.3 安装五个 Skill，并启用下表中适用于本项目的规则。先列出下载源、目标、现有文件差异和待合并的入口。已有内容相同则复用；本地有修改时保留原件并列明待决定项。只在授权的项目根写入。安装完成后从同一根重新打开客户端，用新会话核对发现、调用与分支准入。

1. 核实固定 Tag、Pre-release、实际 release 提交与 `packages.json` 一致。按[云端安装流程](../../handbook/cloud-first-agent-onboarding.md)核对每包大小、SHA-256、ZIP 路径与完整文件清单，保留许可证。若该 Release 尚未公开，停止云端安装。目标统一为 `.agents/skills/<name>/`。
2. 安装 git-governance 3.0.0 Stable、embedded-c-module 0.1.1 Preview，以及 embedded-project-init、engineering-workflow、agent-code-review 各 0.1.0 Preview。已安装的 rc.2 三包逐字节相同即可沿用。
3. 核准后将下列入口部署到目标项目根。分段合并 AGENTS.md，保留工程原有规则、手写目录和 CubeMX 生成区边界；Cursor 规则目的文件已存在时先比较、备份并解决差异。重复执行应保持相同内容。

| 包内来源（相对 .agents/skills） | 项目根目标 | 启用范围 |
|---|---|---|
| engineering-workflow/assets/project-agents.md | AGENTS.md | 合并任务、Git 和审查入口，项目初始化按需使用 embedded-project-init/SKILL.md |
| embedded-c-module/assets/agents-c.md | AGENTS.md | 有手写 C/H 时合并并填写实际边界 |
| engineering-workflow/assets/workflow.mdc | .cursor/rules/workflow.mdc | Cursor 项目，所有任务 |
| git-governance/adapters/cursor/git-branch-policy.mdc | .cursor/rules/git-branch-policy.mdc | Cursor 项目，Git 治理 |
| embedded-c-module/assets/c-project.mdc | .cursor/rules/c-project.mdc | Cursor 项目的手写 C/H |

4. Codex 与 Cursor 均打开包含 AGENTS.md、.agents/skills 和适用 .cursor/rules 的根，记录客户端版本、实际工作目录和初始 Skill 清单。Torsor 的 CubeMX 子目录会话需在项目根补验。检查入口引用在该根都存在，Cursor 报告适用规则。给 Orchestrator 一份真实契约，用只读 Git 说明旧 Feature 是否可承接新任务、验收提交是否已到指定目标及下一位责任人。分别报告 INSTALLED、DISCOVERED、INVOKED、FUNCTIONALLY_VERIFIED 与未执行项。
