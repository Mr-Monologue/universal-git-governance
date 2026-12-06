# Urgent Governance Deployment · v3.1.0-rc.3 候选

## 任务契约与验收

S1，契约版本 1。Owner 要求在完成最小分支准入和发行准备后停止。Orchestrator 依仓库 Workflow 源规范核查角色、分支与交付；本轮仅准备本地候选。Implementer 在获准的独立任务分支承接补丁，Reviewer 只核对增量和同一版本的证据，Owner 决定各项 Git 交付授权。W04 的审查与修复账本独立保留。

基线为本地 develop 的 `e2b102f7e97d3a16cbc5d7fc9c04045668bdbd8f`。W04 收口记录见独立提交 `78523638dc04545626533578e69a762f8626473d`。本次范围为 Workflow 契约和包内入口、本仓库 AGENTS.md、项目部署模板与发行说明。

| ID | 实际验收与判定 |
|---|---|
| A1 任务准入 | 仓库根位于 feature/native-workflow-acceptance，HEAD 42aa19c，尚有未跟踪的 W04 材料，且未包含本次 develop 基线。拒绝在该分支追加 RC.3。feature/w04-closeout 虽包含基线，其任务和三个收口文档均属于 W04，也不接续新开发。建议另开 feature/rc3-governance-deployment。 |
| A2 集成核查 | G01 Feature b2427ff 与本地集成 e2b102f 的父树及最终树分别相同。W04 收口提交未进入本地 develop。GitHub 查询远端 develop 为 6e30847，本地领先五个提交；远端 release 为 03e8fca。现有 G01 的本地、远端交付与版本核对用例通过。 |
| A3 部署准备 | 从同一基线和本次增量重建五个包。三个 rc.2 包与已留存公开资产摘要一致，Review 包与 W04 候选一致，Workflow 新增分支准入和 Cursor 入口，使用本次新摘要。见[项目部署模板](../../../templates/workflow/project-deployment.md)。 |

Torsor 回执等级为 USER_REPORTED。rc.2 三包已安装，33/33 文件逐字节一致，Codex 原生发现三包且没有同名版本冲突。Git Governance 3.0.0 已在场，Feature 仍长期执行 develop 的职责。两个新包尚未在 Torsor 部署；Cursor 打开 CubeMX 子目录，项目根发现与实际规则仍待现场回执。W04 原生验收保留 PARTIAL，作为本 Preview 的已知限制。

## 候选交付

拟发布 GitHub Pre-release v3.1.0-rc.3，五个 ZIP 和一个 packages.json。三个历史包保持已公开版本；engineering-workflow 与 agent-code-review 均为首次公开的 0.1.0 Preview。最终清单按 rc.2 字段在固定 release 的实际候选提交上生成，核对文件名、版本、渠道、大小和 SHA-256。先核对本地 develop 相对远端的五个提交与批准的范围，再通过短期分支和 PR 集成远端 develop，按授权晋升固定 release。实际 release 树按既有发布契约完成 CI、回归和复打包；按授权创建并推送 annotated RC Tag、上传六项资产并回验公开下载。main 保持原发行状态。

Task 017 后续工作由安装工具负责人承接：自动检查已安装版本与获准发行版、维护项目版本锁、任务期间冻结所用版本、提供有差异预览和回滚依据的受控升级。复用既有 Cloud Bootstrap 分支，另行验收。本次候选未包含安装器变更。
