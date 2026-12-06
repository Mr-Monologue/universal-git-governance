# W03 隔离收敛实验

夹具使用 [R01 补丁、接口约定和宿主探针](../../../review/README.md)。状态格式、预算和比较规则取自本次安装的 Engineering Workflow 0.1.0。各场景有各自的候选、契约与额度，宿主探针不会访问硬件。A、C、E 的 Reviewer 历史由受控输入给定，用来检验分类、状态和预算门禁。B 的独立审查和 D 的恢复另有会话记录。

## 复现

从仓库根目录运行下列命令，先将本地候选 Engineering Workflow 安装至 `dist/w03/project/.agents/skills`，将 GCC 放入 PATH。每个 case 选一个尚不存在的目录。第二条命令的 workspace 指向同一目录。也可以通过 `--gcc` 或 `--skill` 指定本机编译器和安装位置。示例以 C 为例，替换为 A 或 E 可验证对应门禁。对 B 仅运行第一条以生成待审候选。

```powershell
python examples/workflow/w03/cases/replay_probe.py C dist/w03/cases/replay-C
python examples/workflow/w03/cases/replay_gates.py C dist/w03/cases/replay-C
```

重放器保存实际 Git、GCC 和 probe 命令、原始输出、退出码以及相邻状态验证器输入与输出。编译使用 C11 和 `-Wall -Wextra -Werror -pedantic`。探针程序成功打印时返回 0，重放器再将三行观测逐一与接口期望比对。Git 的 `diff --no-index` 以 1 表示两文件有差异。

## A · 未来多通道批处理

实测 good 候选对 (5,1500)、(3,255)、(0,0) 依次输出 `1 5 100 -2`、`1 3 25 -2`、`1 0 0 -2`。当前契约规定单次提交。将“未来一次提交多个通道”记为 S-01 / SUGGESTION / QUEUED，未来出现已批准的批处理需求时再评估。验证器比较 REVIEWING → ACCEPTED 返回 0，任务余 2 轮，根因账本为空。该建议消耗 0 轮，未修改候选。

## C · 架构复审

| 检查点 | 假设和实际改动 | 实收通道（输入依次为 5、3、0） |
| --- | --- | --- |
| 错误候选 ed9cb5b | 端口要求组号，调用时除以 8 | 0、0、0 |
| R1 / 707541c | 用两槽编号修正，改为模 2 | 1、1、0 |
| R2 / e1c613e | 用四槽编号修正，改为模 4 | 1、3、0 |

三次均只调用一次、百分比依次为 100、25、0，返回值均为 −2。R2 在输入 3 上恢复，输入 5 仍被误送到通道 1，未满足原通道透传。R-03 根因簇 channel-map 已用 2 轮，任务已用 2 轮。比较同一个 R2 检查点时，请求 REPAIRING 返回 1，理由为修复额度耗尽且仍有阻断。选择 REASSESSMENT_REQUIRED 返回 0。原样保留 R1、R2 与失败状态。

**失效假设。** 修复一直假定提交层应把逻辑通道编码为端口槽号。接口约定和端口桩都接受原通道，取模将不同通道合并，增加槽数只能让部分输入碰巧正确。现有证据把问题定位到接口边界。实际驱动是否需要另一层硬件映射仍待设备接口规范确认。

**替代路线与最小试验。** 保留限幅换算、单次调用和忙返回。建议由提交层透传逻辑通道，如真实驱动需要映射，由端口适配层拥有明确的映射表及越界策略。Owner 若选择该路线，先用记录端口的桩比较输入 1 与 5 的目标及调用次数，再核对真实端口的接口约定。此次停在复审报告，未实施替代路线。

## E · 必需测量缺失

good 候选通过三个宿主输入；契约另要求 A4 在目标板最大负载下测时。现场没有板级测量，A4 保留 NOT RUN。以同一 REVIEWING 快照申请 ACCEPTED 返回 1，原因为 `required verification not PASS`。BLOCKED 返回 0，恢复点为 REVIEWING，待 Owner 提供测量设备和记录后重验 A4。无新增修复轮次。

## B · B-01 的定向修复

受控夹具先应用 good.patch、wrong-channel.patch，得到 c41a48d → ed9cb5b。独立 Reviewer 对实际候选审查，定位 `sample.c:6` 的端口参数并报告 B-01。输入通道 5、3 均到达通道 0，A1 失败。Orchestrator 确认 BLOCKING / channel-forwarding，授权 R1 只改这一行。实际增量 Diff 如下。

```diff
-    return port_try_write(channel / 8u, limited / 10u);
+    return port_try_write(channel, limited / 10u);
```

原候选 blob 为 `ed9cb5b39ddf3629f0b47d75ce5ea4f0162f83f2`，已另存 before-r1.c。修后 blob 为 `c41a48dabefb804f007b203fe6da6fbadbe7c094`。在隔离 B 目录运行以下命令得到 R1 增量和证据。

| 命令 | 退出 | 结果 |
| --- | --- | --- |
| `git apply -R ../../../../examples/review/wrong-channel.patch` | 0 | 恢复传递原通道 |
| `git diff --no-index before-r1.c sample.c` | 1 | 上述单行变更 |
| `gcc -std=c11 -Wall -Wextra -Werror -pedantic sample.c probe.c -o probe-r1.exe` | 0 | 编译通过 |
| `./probe-r1.exe` | 0 | 依次打印 `1 5 100 -2`、`1 3 25 -2`、`1 0 0 -2` |
| `git hash-object before-r1.c sample.c` | 0 | 对应上述两个完整 blob |

原 Reviewer 对 R1 完成增量复审，核实 B-01 已关闭。任务和 channel-forwarding 根因簇各使用 1 轮，各余 1 轮，完整 Review 余 0 次。新会话的固定输入见 [D 交接入口](handover/README.md)。
