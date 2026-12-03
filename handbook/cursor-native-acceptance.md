# Cursor 原生验收记录

记录日期：2026-10-21。来源：用户在 Task 016 请求中明确提供的真实项目试点验收事实，
统一标记 **USER_REPORTED**。本轮未访问或开发试点项目，未启动 Cursor 重验，未取得原生事件日志、
会话 ID、逐命令退出码或独立产物快照；这些底层资料为 NOT_AVAILABLE，不编造文件或哈希。
本记录归档用户已确认结果，不将它升级为本助手独立复核的原生证据。

环境：Cursor **3.24.18 / Windows x64**；GitHub Pre-release **v3.1.0-rc.1**；
项目级 `.agents/skills/`。三个 Skill 均安装，用户未被要求手动执行安装命令。
Git Governance 为 Stable 3.0.0，两个 Embedded Skill 为 Draft/Preview 0.1.0。

## 会话分界

- 会话 A（首次安装会话）：安装后未在原生清单发现 Skill；工程初始化、结构验证及幂等性通过。
  Project Init 的实际生成发生于此会话，不能因此宣称“原生发现后生成”通过。
- 会话 B（新建会话）：三个 Skill 均被原生 `available_skills` 发现，并完成只读调用。
  Project Init 此时执行只读验证；C Module 只读取规范，没有业务 C/H 模块生成。
- A/B 仅为本文叙述标识，不是实际会话 ID。未提供精确执行时间、Profile 或逐条调用日志，不推断这些字段。

## 维度定义与矩阵

INSTALLED 指目录安装完成；DISCOVERED 指会话原生可用清单出现；INVOKED 指实际读取并按任务使用；
FUNCTIONALLY_VERIFIED 指指定行为及结果验证。NOT RUN 指相关场景未执行，不等同 FAIL。
以下 PASS 均以 USER_REPORTED 为来源。

| Skill | INSTALLED（A） | DISCOVERED | INVOKED（B） | FUNCTIONALLY_VERIFIED | NOT RUN / 范围 |
| --- | --- | --- | --- | --- | --- |
| git-governance | PASS | A 未发现；B PASS | PASS，只读 | PASS，仅用户确认的只读调用；无逐命令结果独立复核 | Git 写操作、提交/合并/发布行为 |
| embedded-c-module | PASS | A 未发现；B PASS | PASS，规范读取 | PASS，仅规范读取；业务生成不计通过 | 业务 C/H 生成、编译、格式、Doxygen 和业务测试 |
| embedded-project-init | PASS | A 未发现；B PASS | PASS，只读结构验证 | A 初始化/结构/幂等 PASS；B 只读验证 PASS | B 原生发现后的新工程生成；未声明的 Profile |

安装成功不等于原生发现成功；会话 B 成功不能追溯改变会话 A 的发现状态。
本试点只证明指定版本/平台/场景，不推出所有 Cursor 版本或其他 Agent 兼容。

## 兼容性范围

| 环境 | 当前证据 | 尚未验证 |
| --- | --- | --- |
| Codex，既有 Windows CLI 验收现场 | C01—C04 历史通过，来源与限制见索引 | 其他平台/版本泛化；本轮不重放 |
| Cursor 3.24.18，Windows x64 | 用户报告三 Skill 安装、新会话发现、只读调用；跨会话 Project Init 功能证据 | C Module 业务生成；发现后 Project Init 新生成；其他版本/平台 |
| GitHub Copilot | 文档/格式适配说明，未取得原生通过证据 | 原生发现、调用、功能均 NOT RUN |
| 其他 Agent | 无本次验收依据 | NOT RUN |

建议后续在单独授权下保存可审阅的 Cursor 原始记录，补齐新会话中的业务模块生成与初始化验收。
本轮不为补证访问业务工程，不执行任何下一阶段任务。
见 [云端安装流程](cloud-first-agent-onboarding.md)、[原生汇总](skill-native-acceptance-summary.md)。

## Task 016 本地质量验证

以下为本助手在 2026-10-21 实际运行的自动化结果，与上文 USER_REPORTED 原生事实分开记录。

| 检查 | 结果 |
| --- | --- |
| validate.py、validate_repository.py | PASS |
| validate_embedded_c.py、两个 Skill validate 脚本 | PASS |
| 两个 Skill sync --check | PASS；8 个规范副本与 6 个工程副本一致 |
| validate_skill_distribution.py | PASS；3 项 Catalog、资源与确定性 ZIP |
| 本次全部 7 个 Markdown 文件的本地链接及围栏检查 | PASS；不检查外网 URL 可达性与标题锚点 |
| unittest discover -s tests -v | 100 项：98 PASS、0 FAIL、2 NOT RUN；耗时 38.963 秒 |
| 分发回归（纳入上述单测） | 安装、重复执行、校验、独立运行、升级、移除与失败恢复 PASS |
| Windows 符号链接场景 | 2 项 NOT RUN：WinError 1314；工程及分发真实 Junction 检查 PASS |
| 本轮原生会话与远端 CI | NOT RUN；不重放 Codex C01—C04，不启动 Cursor，不 Push |

本轮仅更新文档，不修改三个 Skill、版本、11 项 ACCEPTED 风格、发布包或业务工程。
