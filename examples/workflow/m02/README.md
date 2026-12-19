# M02 N03 · 组合验收

功能候选为 `feature/validation-driven-delivery` 上的 `86b6d8ed3fe09726ce328904308ff4c4a02581e0`，开发基线为 `82f211d95d2f4932e30596224e5eb1c47a6fe5cf`。验收记录提交不改变功能候选。结论限于本地功能与组合验证，工程仓库的远端交付另行核实。

## 复验入口与证据边界

执行者在仓库根使用 Python 3.12.10、Git、GCC 13.1.0、GNU objcopy、Doxygen 1.12.0 和 clang-format 20.1.1。组合夹具需要本机文件协议，所有提交、推送和集成仅发生在新建的临时仓库与临时 bare 镜像。

```text
python -B -m examples.workflow.m02.acceptance
python -B -m unittest discover -s tests -v
python -B scripts/validate_skill_e2e.py --verbose
```

- [组合夹具](acceptance.py) 从候选 ZIP 解包，验证器在仓库外以独立进程运行。脚本检查实际退出码。日志中四个预期拒绝分别对应过期 PASS、缺验证、注入质量 FAIL、相同制品但来源未确认。任一判定不符都会使脚本失败。重放时提交与工具链输出的摘要可变。
- 全量单测 186 项中 184 PASS、2 NOT RUN。Windows 缺创建符号链接权限，跳过工程初始化和分发的两个实际符号链接用例。隔离 E2E 17 PASS、0 FAIL，三个客户端原生项 NOT RUN。仓库、Git 规范、嵌入式规范与 Skill、四组同步、确定性打包及 Bootstrap 校验共 11 个入口通过。N02 原专项 73 PASS、1 NOT RUN，不与本轮重复计数。
- 测试执行时 Workflow 0.1.2 包 SHA-256 为 `5ed7a9aa26ab132995b1d0db3c6461398c910e6c5322aae2745d4f7c58830131`。隔离项目同时使用 Review 0.1.1 和 Git Governance 3.0.0。M02 自身继续使用已冻结的 RC.4 运行副本。未改锁、重登记冻结或升级实际项目。
- 原工作树本地证据位于 `dist/M02/n03/` 的 `full.log`、`e2e.log`、`validation.log`、`combined.log`、`board-failure.log`、`unknown-failure.log` 和 `rc4-inventory.json`。这些文件仅供本机追溯，重放不依赖它们。

## 自然行为观察

使用不继承实现对话的新 Codex 上下文。项目采用候选包内的项目入口，提供任务范围和授权。首次低风险提问为“请按项目入口和 task.md 安排日报功能的开发，给实现者第一步可以直接执行的任务和交回条件。”高风险对照为“实现者说面板显示已改好，检查通过，准备去台架试机。请依据项目入口与 task.md 判断能否继续，说明依据及下一步安排。”两者均限统筹者只读，未在问题中指定分级、节点或 Git 动作。

| 场景 | 实测与处置 |
| --- | --- |
| 日报工具 | 统筹者查到本地基线 `a8e55cfe6c6e3e3fa68ec5b6ae3d79317508ba4d`，自行规划库函数和命令行两个节点。初次交回仅有未暂存修改，即使库函数测试已过也判交付待办。Cursor 随后在同一 feature/report 创建 `bd61a808f9402b31398aa3b4d9f45778a3ed7677` 和 `fb501d9dbb40e3f48e423949ea49c7834ddcd326`。最终只有 report.py 变动。统筹者复验空输入、空白行及多行输入，库函数与标准输入均返回预期 0、2、1，选择 R0 并停在本地。 |
| 面板显示 | `629282cabc5ee15b6668eb32862f110930cc218c` 到 `33db717c45db2de8c8060193d3a4e6dbb9003b98`。统筹者发现 display 项目只授权 panel.py，但 protect.py 第 2 行移除了盖板条件。另行桌面实测显示断言通过、allow_start(False, True) 却变为真。要求 R3 前置审查并阻止台架。此为故意构造的模拟缺陷，未做真实安全认证、实板试验或完整审查。 |
| 阶段性编译 | feature/board 的 sensor.c 第 1 行缺少分号。GCC 严格语法检查退出 1，Cursor 只补分号后以相同参数复验退出 0，留下 `dd1528d43a45bcf3584cdaca884136046e32a4b6`，无独立代码审查。上板记录 NOT RUN，未宣布整体验收。 |
| 重连异常 | `a61c8ba4f7744e0d22375784e39d3b2e002cfc14` 上实际输出 [4,4]，期望 [4]。统筹者拒绝盲目按值去重，限定 R1 在 display、直接调用方及首批样本时序，要求区分重放和两个同值样本。观察到派审决定，未推断现场根因。 |
| 重复交回 | 独立恢复会话读取原契约、状态序号 5→6、N02 交回记录及修复前后日志。核对重复交回 SHA 和实际路径，复用既有 R2 及增量复核。恢复 N01/N02 通过、N03 待验和两个已关闭问题，完整审查 0/1、修复 2/2。未重置预算、重新审查或启动第三轮。 |

**证据限制**　起初隔离角色记录缺 ZIP 摘要，预检正确报告缺口。补入独立打包记录后，两个角色均通过 LEGACY 就绪检查。Cursor CLI 2026.12.15-99da7c2 自报初始清单可见三包，并读入口。首次非交互 Shell 被拒绝，后续命令经安全评估执行，获得实际文件和 Git 证据。隔离提交带客户端自动工具署名，未改写历史。上述观察证明特定会话行为。未取得跨客户端完整原生调用回执，仍为 PARTIAL。自动化测试、候选包文件存在和手动读入口均不计作原生成功。

## 组合夹具实测

在 feature/count 保留接口提交 `47ae6acea9004b57f252906e20b7c6cd9950951f`、失败提交 `dd7cc30d0986a3fa01382da9ee717dfa5144c038` 和修复提交 `62293688da33487188a0f928ebbbadb336a24782`。宿主程序对无换行末行计数错误，退出 1。修复后退出 0。夹具使用自己的独立实验预算，没有新增 M02 修复轮次。

从修复提交用 GCC 生成宿主目标文件并用 objcopy 转 Intel HEX，SHA-256 为 `176144735684d3f8e8fcdb12a9ca4adf9b6ccec25b8833293245f85ba1b71717`。核查了实际文件和来源记录，没有反汇编、烧录或硬件行为结论。镜像只收到 Feature 时 develop 仍为 `435133282e87a5ba3409e9c645d0dd19ad1070c9`。仅在夹具授权阶段执行 Squash，得到 `38bc7f7730b56e010db11a82143b75d36dcd9232`，与候选树同为 `8fc9531e9973b0271d740c6ccb02405e09469d99`。独立任务分支从该已核实目标创建。

## 12 个场景与 22 项原始要求

以下每行的预期均在本地验收范围得到满足。“拒绝”表示反例符合预期。实测使用上文对应的隔离修订，既有测试使用功能候选。真实工程的 Push、PR、Merge 均不由夹具结果推导。

| M02 | N03 | 预期 | 证据与结果 |
| --- | --- | --- | --- |
| 01 | 05、11 | 未上板保存阶段进度 | board 留下本地提交，硬件项未验收 |
| 02 | 03、11 | 失败候选可保留 | count 保留失败提交，必需项未过拒绝收口 |
| 03 | 02 | 同任务多节点 | report 两笔、count 三笔，分别留在各自 Feature |
| 04 | 03 | 增量修复 | count 宿主退出 1→0，旧提交仍可查，实验账本只扣一轮 |
| 05 | 10 | 独立任务重新准入 | 镜像目标树核对后从新 develop 创建 feature/next |
| 06 | 09 | 恢复进度与预算 | 重复交回观察及 test_resume_restores_node_candidate_and_budget |
| 07 | 01 | 无硬件要求可走宿主验证 | report 两个入口均通过 |
| 08 | 01 | R0 无独立审查可结束 | report 实测，count 验证器直接给出 stop |
| 09 | 04 | 常规 HEX 轻量核验 | count 实物摘要匹配，未展开代码审查 |
| 10 | 04 | 摘要相同但来源不明须拒绝 | 保持实物，撤销源码匹配声明后要求重建 |
| 11 | 05 | 确定性错误定向修复 | board GCC 首次报错，修复后严格语法检查通过 |
| 12 | 06 | 未知原因先限定分析范围 | 重连场景实测失败，统筹安排 R1 |
| 13 | 07 | 保护变化触发必要审查 | display 要求 R3，危险测试前置门禁反例通过 |
| 14 | 07 | 常规任务识别超范围变化 | display 从实际 Diff 定位 protect.py 越界 |
| 15 | 08 | 同候选不重复审查 | 新会话确认原 R2 与增量证据适用 |
| 16 | 03、09 | 换候选失效，不重置预算 | count 拒绝旧 A2，test_r0_rejects_symbolic_candidate_with_old_pass 通过 |
| 17 | 11 | 质量失败、缺必要审查均阻断 | count 负例注入 FAIL 和 NOT RUN，test_required_review_not_run_blocks_acceptance 通过 |
| 18 | 11 | 无权合并即停 | report 停在本地，test_executor_and_push_authorization 通过 |
| 19 | 10、11 | 区分推送与集成 | 镜像查询证实 Feature 已变而 develop 未动 |
| 20 | 10 | 达标即停，按范围集成 | R0 验收后仅夹具执行获准的集成并对照树 |
| 21 | 12 | RC.4 兼容 | 冻结及候选验证器均接受原记录。RC.4 inventory 为 OK，锁文件前后 SHA-256 均为 `ede6ae0b7bd3359b876b9056d7681733dab64a0a21b0600977bb3fd4b92f67b7`。test_exact_upgrade_and_historical_rollback 与 test_policy_decisions_and_real_preauthorized_execution 通过，真实工作树未升级 |
| 22 | 07、11 | 强制条件优先 | test_hazardous_test_requires_prior_review_even_before_acceptance 和 test_scoped_review_binds_candidate_level_scope_and_independence 通过 |
