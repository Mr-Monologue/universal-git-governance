# 项目部署与迁移

新建、接管、迁移、恢复可将[项目接入卡](../../templates/embedded-project/project-setup.md)交给 Agent。历史 RC.1/2 各三包，RC.3/4 各五包。新发行若包含 software-architecture，只有跨模块设计需要时才选用。旧项目先核对锁、收据、事务和冻结，保留规则与自定义文件，仅按批准计划变更所选包。使用 Workflow 0.1.1 或更新版本请直接看下文运行器部署步骤。

## 固定 RC.3 的项目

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

## 采用 Workflow 0.1.1 或更新版本的项目

RC.3 的 Workflow 0.1.0 可以继续用原角色预检。采用下一版时，从 Owner 已批准的分发记录核对项目选择、包版本及来源；已发布 RC.3 项目按原锁决定是否迁移。新安装包与运行器单独核验，在正在进行的任务中先保护原有冻结。

1. 用独立取得的批准摘要或受信签名检查对应版本的 `checksums.json`，核对仓库、发行 Tag、源提交和资产。与同一下载目录内另一份未经验证的摘要相符，不能单独作为批准依据。候选包只用于明确批准的隔离验收。准备正式业务部署时先核对官方 Release 已实际公开。
2. Agent 验证该发行自己的清单和项目所选包，再核对 Bootstrap 和 Catalog 的原始字节及大小。分别部署到项目根的 `.agents/bootstrap/cloud-bootstrap.pyz` 和 `.agents/bootstrap/bootstrap-v1.json`。保留已有不同版本，预览差异并取得替换授权。将两项可信摘要的**外部批准来源**交给各角色；绝不从项目内就绪记录自动加载新运行器或新摘要。
3. 合并新包中的 AGENTS.md 片段和适用 Cursor Rules，记录本任务就绪记录位置、允许的联网边界和批准的工具身份。Agent 在普通开工、恢复、交接、任务完成及切换时主动运行事件 Preflight。开发者可以直接说“检查这个模块的计算结果”，无需在每次请求中另行提醒。
4. 对部署后的实际项目根，使用安装包 README 所列的独立命令验证，记录运行器/清单身份、角色、任务和只读结果。原生发现、调用及 Agent 主动检查分别由实际会话记录证明。[发行与迁移说明](../../tools/cloud-bootstrap/README.md)

对于新发行的运行器及 Catalog，Agent 每次调用 Preflight 时应传入同一套独立批准的 `--runner-sha256` 和 `--catalog-sha256`。可将已验证的物料版本、外部批准记录位置、配置后的就绪文件及调用入口记入项目 AGENTS.md。两项固定值只适用于对应发行。运行器的实际文件名可随发行带版本，部署时统一定位为 `.agents/bootstrap/cloud-bootstrap.pyz`。
