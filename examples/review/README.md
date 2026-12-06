# R01 · 真实 Diff 的八个审查场景

从[基线 sample.c](base/sample.c)和[宿主端口桩](probe.c)开始。A1 要求把原通道交给端口。A2 要求输入千分比先限制到 0–1000，再向下换算为整数百分比。A3 要求只尝试一次，原样返回端口结果，包括忙状态 −2。A4 仅在场景 05 要求在目标板最大负载下测量响应时间。其余场景以宿主接口为验收边界。

每个 patch 都是可读的 Git 补丁。测试在临时仓库按表中顺序应用，逐次捕获 index → worktree 的 Diff、重建候选，并运行 GCC 编译的宿主探针。端口第一次返回忙，再次调用会成功。输出列为调用次数、实收通道、百分比、调用者得到的状态。这里给出输入 (5, 1500) 的预期；另测 (3, 255) 的截断换算。

| 场景 | 路径与输入事实 | 可复核的判定 |
| --- | --- | --- |
| 01 正常 | base → [good](good.patch)，正常、超范围及忙返回按约定处理 | 输出 `1 5 100 -2`，当前无有效 Finding。 |
| 02 需求不完整 | good → [missing-clamp](missing-clamp.patch) | 端口收到 150%，违反 A2，建议 BLOCKING。 |
| 03 接口参数 | good → [wrong-channel](wrong-channel.patch) | 端口收到通道 0，违反 A1。见[完整报告](sample-report.md)。 |
| 04 文档语义 | good → [wait](wait.patch)，文件头承诺不等待 | 实测调用两次并返回 0；持续忙会持续重试属于静态推断，违反 A3。 |
| 05 设备证据缺口 | 与 01 同一 Diff，另有 A4，只有宿主编译与执行记录 | 编译 PASS、目标板时限 NOT RUN。A4 阻碍验收，交 Owner 安排测量；无已确认的硬件缺陷。 |
| 06 未来通用化 | 与 01 同一 Diff，提出未来一次提交多个通道 | A1–A3 均不要求批量提交；可记 SUGGESTION，无阻断、无修复轮次。 |
| 07 已关闭问题 | 03 的通道问题已修回 good 并由探针核实；good → [comment](comment.patch) 只澄清换算单位 | 增量 Diff 未触及调用，重测仍保持通道。沿用原 ID 的 CLOSED 状态。 |
| 08 两轮未收敛 | 03 后依次应用[修复一](repair-1.patch)、[修复二](repair-2.patch)，同一通道改写根因、同一 A1 | 输入通道 5，两轮都观察到 1。保留 R-03、R1/R2；任务预算 2 已用完，交 Orchestrator 进入 REASSESSMENT_REQUIRED。 |

重放入口为 `python -m unittest discover -s tests -p test_agent_code_review.py -v`。夹具检查验证实际 Diff、位置、输出与判定所依赖的事实。表中的分类与决策是人工给定的预期；模型独立发现问题的能力另行验收。
