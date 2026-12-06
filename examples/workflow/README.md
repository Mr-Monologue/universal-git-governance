# 工作流协议桌面推演

五个独立安装包的实际联用、宿主 ADC 实验及跨会话交接见 [W03 集成验收记录](w03/README.md)。

下面的输入、角色、候选标识及输出均为教学夹具。每行独立开始，默认任务有一次完整审查和两个共享修复名额。先遮住“预期判定”，从输入写下下一状态、依据和任务剩余轮次，再按[状态协议](../../standards/workflow/TASK_CONTRACT.md)和[收敛协议](../../standards/workflow/CONVERGENCE_PROTOCOL.md)核对。这里的 ACCEPTED 表示给定事实下应作的决定；这些样例没有运行真实项目、Agent 或硬件。

| 场景 | 给定契约、证据和操作 | 预期判定及停止点 |
|---|---|---|
| Case 01 正常开发 | S2 的 A1 要求两条输入返回 2。宿主测试得到 2，空输入返回 0，质量检查通过。独立 Reviewer 已逐项核对候选及证据，无开放阻断。 | FUNCTION_VALIDATION → QUALITY_CHECK → REVIEWING → ACCEPTED。记录 A1 和候选，余 2 轮，停止。 |
| Case 02 非必要优化 | A1 只要求固定文本输入。已满足 Case 01 的门禁；初审时有人建议为未来的二进制输入先做插件层。未给出失败输入或现有使用者。 | SUGGESTION，说明目标边界并关闭建议。REVIEWING → ACCEPTED，余 2 轮。若将来有正式需求，按新任务评估。 |
| Case 03 当前缺陷 | S2 契约 A2 要求最后一行即使没有换行也计数。初审复现两行只得 1。I-3 属于“结尾刷新”簇；R1 修改尾部处理，两行得到 2，空输入仍为 0。 | BLOCKING。REVIEWING → REPAIRING → FUNCTION_VALIDATION → QUALITY_CHECK → REVIEWING。增量复核尾部分支、受影响调用方及两个结果后关闭 I-3，其他条目已通过，进入 ACCEPTED，余 1 轮。 |
| Case 04 两轮不收敛 | A3 要求重试后同一条记录仅提交一次。I-4 重复计数、I-5 重复通知都源于提交状态有两个写者。R1 调整首次写入顺序，重放仍通知两次；R2 增加重试标志，中断恢复仍重复计数。 | 两次 FUNCTION_VALIDATION 均 FAIL。两个 ID 共用一个簇和两个任务轮次。余 0，进入 REASSESSMENT_REQUIRED。报告保留解析器及复现输入，比较单一提交所有者方案，建议先用“提交后、确认前中断”的模拟重放验证一次提交；接口调整待 Owner 决定。 |
| Case 05 新证据 | 接 Case 03，已有一轮修复并 ACCEPTED。新的分块输入复现同一尾部记录被漏计；证据只影响尾部契约。 | 追加重开 I-3 的证据，ACCEPTED → REVIEWING。沿用同一根因，余 1 轮；只有实施 R2 时才减为 0。重新验证前不能恢复验收结论。 |
| Case 06 硬件缺失 | S1 明确要求在指定台架实测超时信号。编译和静态检查 PASS，台架不可用，测量为 NOT RUN。 | FUNCTION_VALIDATION → BLOCKED。记录所需设备、接线和解除条件，由 Owner 确认台架可用后恢复采集。余 2 轮。 |
| Case 07 会话恢复 | 读取[交接快照](handover.json)。模拟交接记录确认契约与候选未漂移，R1 结果仍可读取。原完整审查已结束，I-7 尚待复核。 | 从 REVIEWING 接续增量复审，仅核对结尾修复、两个用例及受影响接口。剩余 1 轮，完整审查余 0；未读到原证据时先 BLOCKED。 |
| Case 08 质量底线 | S1 的 A4 同时要求样例输出可读且发送前验证长度。正常帧已跑通，越界输入仍抵达发送接口。 | BLOCKING。FUNCTION_VALIDATION → REPAIRING，禁止进入受该前提约束的实验。确认原因、安排定向修复，修改前余 2 轮，首次实际修改后余 1 轮。 |

**变体核对**：若 Case 02 已有测量证实内存浪费，但仍满足当前契约的资源上限，则记录 DEFERRED，安排 S3 量化处理；若上限本身尚未确定且影响验收，则记录 DECISION_REQUIRED，请 Owner 给出依据。这两种输入都应保留原始证据。

**重放入口**：从仓库根执行 `python -m unittest discover -s tests -p test_workflow_assets.py -v` 检查夹具、模板及文档链接。场景判定按上表人工推演；结构检查结果与独立 Review、真实系统测试分别记录。
