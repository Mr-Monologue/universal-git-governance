# 工程开发过程治理

在任务启动、移交、复审及验收时使用本组 Standard。项目正式规则、强制约束和 Owner 授权始终适用。规则分别在下列五份文件维护。

| 遇到的问题 | 规范入口 |
|---|---|
| 模块现在要证明什么？ | [工程原则与开发阶段](ENGINEERING_WORKFLOW_STANDARD.md) |
| 工作做到哪里可以停？如何恢复？ | [任务契约与状态协议](TASK_CONTRACT.md) |
| 谁提问题，谁分类，谁作决定？ | [角色与问题处理](AGENT_ROLE_PROTOCOL.md) |
| 这个会话具备当前角色需要的能力吗？ | [角色能力与 Skill 部署](ROLE_SKILL_DEPLOYMENT.md) |
| 本轮应修什么，何时重新检查方案？ | [有限迭代与架构复审](CONVERGENCE_PROTOCOL.md) |

短任务可直接填写[单页契约](../../templates/workflow/task-contract.md)，沿用项目已有的测试和问题记录。未声明节点时按单一隐含节点处理。跨模块任务可复制[结构化契约](../../templates/workflow/task-contract.json)与[交接状态](../../templates/workflow/task-state.json)；需要多节点时在同一契约上追加可选 `nodes` / `review` 字段。用[八个桌面推演](../../examples/workflow/README.md)练习判定。Git 操作分别遵守[完整 Git 治理规范](../../git-governance/references/GIT_GOVERNANCE.md)。普通 Feature 提交保存进度，最终 ACCEPTED 仍取决于当前候选上的必需证据。
