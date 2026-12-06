# W03 · 五个 Skill 的集成验收

**本地 S1 实验**使用一个独立 Git 工程验证从派工到停止的整条链路。正常 ADC 任务已到 ACCEPTED。全文中的“独立会话”指 Codex 协作工具创建的新上下文，“直接读取”指从安装目录打开 Skill，“原生调用”需要客户端自身的发现与选用记录。

## 工程师交付摘要

调用链为宿主调用者 → `adc_offset_mv(sample, zero)` → 整数毫伏。sample 和 zero 是 16 位无符号计数。实现先判断零偏，正差使用 32 位中间量，并在 4095 计数处饱和。设 d 为限幅后的差值，输出为 floor((3300 × d + 2047) / 4095) mV，范围 0–3300 mV。最大分子 13,515,547，适合 32 位计算。接口只使用局部数据。滤波、硬件、ISR 和 DMA 在本次范围之外。

[任务契约](contract.json)确定 A1 功能、A2 质量、A3 独立审查三个停止条件。[实际 Git 补丁](adc.patch)包含头文件、实现和宿主测试。隔离仓库 Base 为 `36d1097734b127662ad9c80ee20fc340d8594766`，送审 index tree 为 `4379d581773c452f0392353782ae5621b7e5ed9f`。与重新初始化的 firmware 工程及批准的格式配置比较，只有契约列出的三个文件有变化。

## 安装、角色与证据

三个既有云端包来自本机保存的 rc.2 公网下载件，另两个来自已验收的本地 Preview ZIP。逐一比对已知大小、SHA-256、归档路径和解压文件内容，同时与当前确定性打包结果逐字节比较。五个安装实例位于实验工程的同一 `.agents/skills/`。角色预检另核对可见的用户级目录；四种角色按所需能力均可开工。制品身份见[校验清单](packages.json)。

| 包及版本 | 实验中实际完成的工作（直接读取 / CLI 路径） |
| --- | --- |
| git-governance 3.0.0 Stable | 核对 R01 授权、只集成已验收树，创建 W03 分支；独立实验按固定 Git 基线、候选清单及暂存 Diff 交接。 |
| embedded-project-init 0.1.0 Preview | 以 firmware Profile 预览、生成并验证隔离目录。项目根的格式配置另取自 embedded-c-module 的已验收副本。 |
| embedded-c-module 0.1.1 Preview | Implementer 读取入口、模板、编码规范与清单；安装包的 check_quality.py 实际驱动 Doxygen 和 clang-format 检查全部三个文件。 |
| engineering-workflow 0.1.0 Preview | Orchestrator 冻结契约、派工、记录状态和剩余预算；包内 preflight 与 validate_state 核对角色、相邻检查点、验收与停止动作。 |
| agent-code-review 0.1.0 Preview | 独立 Reviewer 读取项目安装包，直接检查 ADC 和案例 B 的实际变更并运行宿主验证；B 修复后沿原 ID 做增量复审。 |

本机分发版本为 Codex Desktop 26.1120.6357.0，附带 CLI 0.171.0-alpha.13.2。正常任务的 Orchestrator 为主会话，Implementer 为 `adc_builder`，Reviewer 为 `independent_reviewer`；两个子会话各自以空父对话上下文启动，通过契约、文件及候选交接。收敛案例的实现和受控重放由 `case_operator` 完成。执行端为 Codex；推理模型的具体构建快照未取得。角色属于本次分工。

五包的 **INSTALLED** 已验证。上述直接读取、CLI 或人工执行协议的 **FUNCTIONALLY_VERIFIED** 仅覆盖表中路径。客户端的 **DISCOVERED / INVOKED** 均未确认。一次临时只读 Codex CLI 原生探针建立了会话，但采样请求反复超时，80 秒后停止，未取得 Skill 清单或选用记录。Cursor 原生会话 NOT RUN。

## 正常开发

1. 从 PLANNED 开始，检查点 1 将契约和独立安装位置交给 Implementer。其在 12:10:51 UTC 首次运行宿主程序，9 个用例均通过。GCC 13.1.0 按 C11 严格告警构建成功。
2. Doxygen 1.12.0 和 clang-format 20.1.3 的包内检查均返回 0；三个源码文件检查前后 SHA-256 一致。[实现者实测摘录](implementation.txt)
3. 独立 Reviewer 对照实际 Git index、工作树、接口和断言，自行重编运行 9 个用例，并再次执行两项质量检查。A1–A3 通过，无有效 Finding。[Reviewer 实测摘录](reviewer.txt)
4. 相邻状态检查从 [REVIEWING](reviewing.json) 到 [ACCEPTED](accepted.json) 返回 0，允许的下一动作是 stop。正常工程到此停止。快照中的 implementation.log 和 reviewer.log 指向隔离实验原始日志；上面两个文本保留相应的可携带摘录。

## 收敛、效率与维护

D 由全新的 `resume_handoff` 会话接手。它核对交接快照与现场文件的摘要，重建通道候选 blob `c41a48d` 并实跑三个输入。B-01 保持 CLOSED，R1 保留，完整审查额度剩 0，任务及根因修复各剩 1。序号 6 从 REVIEWING 进入 ACCEPTED，安装版验证器两次比较相邻记录均退出 0，下一动作为 stop。[恢复后的快照](cases/handover/accepted.json)

[A–E 案例证据与重放入口](cases/README.md)区分了人工给定的场景和真实 Reviewer 行为。A 的批处理建议消耗 0 轮。B 的端口收到通道 0，独立 Reviewer 从 sample.c 第 6 行定位误传组号。经统筹者定向授权，R1 只恢复一行通道透传，原 Reviewer 重跑探针后关闭 B-01。C 的两个失败修复未能恢复通道 5，第三轮请求返回 1，架构复审状态返回 0；替代路线停在验证建议。E 的必需板级测量为 NOT RUN，接受请求返回 1，BLOCKED 返回 0。[D 恢复输入](cases/handover/README.md)

| 指标 | 正常 ADC | 独立案例 B |
| --- | --- | --- |
| 首次功能通过耗时 | 从 12:07:42.447 UTC 发出实现检查点至 12:10:51.644 UTC，189.2 秒 | 未单独计时 |
| 完整审查 / 增量复审 | 1 / 0 | 1 / 1 |
| 实际定向修复 / 剩余任务预算 | 0 / 2 | 1 / 1 |
| 有效 Finding / 开放阻断 | 0 / 0 | 1 / 0 |
| 无关源码修改 / 重开已关闭项 | 0 / 0 | 0 / 0 |

正常任务未提出非阻断事项；A 单独提供 1 条受控建议。C 的两轮是独立夹具的失败历史，未计入正常交付效率。用户在任务书之后的追加技术决策或人工转交通信为 0 次；工具执行权限审批没有单独按人工交互计时。

| 集中队列 | 来源与影响 | 处理方向 / 重开条件 |
| --- | --- | --- |
| W03-N01 | Codex 原生探针超时，Cursor 缺本次会话证据。跨客户端发现及选用待验。 | 在可用的新客户端会话中请求“请从本会话原生清单找到项目的 engineering-workflow，执行一次 START 并给出停止条件与调用依据”。记录客户端版本、包来源、发现清单与调用轨迹。 |
| S-01（受控） | 单次端口提交已满足契约，未来批量接口属范围外建议。 | 仅在 Owner 批准批量场景后评估。 |

## 最终结论

本地集成 **PASS**，真实独立上下文中的开发、审查、定向修复、增量复审和恢复均已执行。包括原生客户端取证的总体状态为 **PARTIAL**，剩余项为 W03-N01。Owner 可基于宿主实验作本地验收决定。

候选冻结后的全量单测运行 126 项，124 PASS、0 FAIL、2 NOT RUN（Windows 符号链接权限）。隔离 E2E 为 17 PASS、0 FAIL、3 NOT RUN（Codex、Cursor、GitHub Copilot 原生检查）。仓库与模块验证、四个同步入口、确定性分发、五个已安装包的逐文件完整性、文档链接及 Git 差异检查全部通过。原始回归日志在本次实验的 `dist/w03/unit-tests.log`、`e2e.log` 和 `repository.log` 中。
