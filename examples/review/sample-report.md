# 场景 03 · 审查报告样例

## A. 审查范围

任务 SAMPLE，S1，模式 REVIEW。教学样例。只审 sample.c 的 index → worktree 差异，Base blob 为 `c41a48dabefb804f007b203fe6da6fbadbe7c094`，Head blob 为 `ed9cb5b39ddf3629f0b47d75ce5ea4f0162f83f2`。输入材料为[通道补丁](wrong-channel.patch)、A1–A3 及[宿主探针](probe.c)。

## B. 变更摘要

submit 仍将千分比截断为整数百分比，但传给端口的第一个参数由调用者通道变成了通道号除以 8 的整数商。

## C. 有效发现

**R-03 · Head sample.c:6 · A1 · 建议 BLOCKING**。传入通道 5 时，应向通道 5 提交，实际端口桩读到 0。非零通道的请求会被路由到其他通道。证据状态 VERIFIED（宿主接口）；候选的第 6 行把通道 5 映射为组号 0 后传给 port_try_write。建议恢复通道直传，重测至少两个不同非零通道。

交给统筹者的字段示例：

```json
{
  "id": "R-03",
  "requirement": "A1",
  "location": "sample.c:6 @ ed9cb5b",
  "evidence": "submit(5,1500): port observed channel=0, expected 5",
  "evidence_status": "VERIFIED",
  "hypothesis": "端口收到通道组号，接口要求原始通道号",
  "cluster": "channel-forwarding",
  "round_ids": [],
  "proposed_classification": "BLOCKING",
  "reason": "当前任务要求完整传递调用者通道",
  "reopen_if": "出现新的通道误路由实测或相关调用参数再次变化"
}
```

## D. 延后事项

无。

## E. 验证证据

宿主探针用 GCC 编译并调用候选。输入 (5, 1500) 的预期为 `1 5 100 -2`，该候选输出 `1 0 100 -2`，A1 FAIL；该输入的 A2 饱和及 A3 尝试次数、返回值符合预期。真实外设 NOT RUN，场景 03 的验收边界为端口接口。

## F. 审查结论

R-03 阻碍 A1，交 Orchestrator 确认分类并决定是否派修。该报告不写回任务状态。

## G. 变更理解

调用者 → submit(channel, permille) → port_try_write(channel / 8, percent)。令 p 是千分比输入，q 是端口需要的整数百分比；q = floor(min(p, 1000) / 10)。数值转换仍有效，问题位于同一次调用中的通道选择。
