# 工程接入卡

> 请按以下资料接入当前项目。先核实目录、现有规则和权限，简述计划及冲突。由 Agent 在授权内执行和验证，保留我的代码、规则、目录与 Git 历史。不确定的内容先从项目取证。

| 填已知项 | 我的项目 |
| --- | --- |
| 场景、名称、实际根目录 | NEW / ADOPT / MIGRATE / RECOVER，… |
| 类型、Profile | firmware / embedded-fullstack / robotics / 沿用原结构 |
| 平台、工具链版本、构建方式 | … |
| Git 远端、来源分支、任务分支、集成策略 | … |
| 角色与本次权限 | Codex …，Cursor …，安装、规则编辑、Git 操作分别说明 |
| 所需 Skill、精确发行与版本、策略 | …，fixed / notify / controlled / preauthorized |
| 编码要求、验证方法、硬件限制 | … |

## Agent 只走适用的一条路径

- **NEW** 空工程按需用 embedded-project-init 先 dry-run 再生成并验证骨架。无对应 Profile 可跳过。仓库初始化另看授权。
- **ADOPT** 对照原构建结果和 Git 状态，不重排目录。用 inventory 核对收据及文件，已装内容与可信库存逐文件相同时列出所有匹配来源，确认后纳入锁。保留未知文件和本地修改。
- **MIGRATE** 先查 inventory、operation-status、任务冻结和恢复依据。无锁先接管。对实际变化的包预览 upgrade，按策略核对精确计划和授权，完成后复核收据、锁和构建。中断先恢复，指定版本回退另行预览 rollback。
- **RECOVER** 核实原提交、契约、冻结和预算。按锁恢复缺失版本与工具链，复验后从原检查点 resume。缺记录找原工作树或备份，不重建冻结来掩盖漂移。

## 共用部署步骤

公共目录可存放源码、下载缓存和工具。依据独立批准的发行身份和摘要核验 Cloud Bootstrap、Catalog 及资产。仅安装所选精确版本，先预览，经授权执行并用 lock 建立或核对项目 `.agents/skills.lock.json`。Codex 与 Cursor 共用项目 `.agents/skills/`，不链接到可变的公共副本。策略 fixed 保持版本，notify 仅提示，controlled 逐计划批准，preauthorized 仅按批准的转换及条件执行。

启用 Workflow 时将核验后的运行器和清单放入 `.agents/bootstrap/`，按所装 README 成对传入可信摘要。按需合并 AGENTS.md 片段与 Cursor 规则，不覆盖用户内容，不预建架构文档。运行角色 Preflight（恢复用 resume），新会话分别记录发现和调用。交回实际版本、变更、验证结果及未验证项。
