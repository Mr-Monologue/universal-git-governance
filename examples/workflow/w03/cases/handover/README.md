# D 交接入口

任务为 W03-CASE-B v1。恢复者从本目录的 contract.json、previous.json 和 current.json 开始，对照实际工程 `dist/w03/cases/B/` 的 before-r1.c、sample.c、probe.c、r1.diff、r1.txt 和 commands.json。安装的只读状态验证器为 `dist/w03/project/.agents/skills/engineering-workflow/scripts/validate_state.py`。

previous 为进增量复审后的快照，current 为同一 REVIEWING 检查点登记复核结果后的快照，本次写入未产生状态迁移。新 Agent 自行核实当前候选、已审范围、问题及轮次、任务和根因额度、允许的下一步。将恢复结果回报 Orchestrator。需要重建夹具时，参照上级 README 的 B 命令在另一新目录重放。
