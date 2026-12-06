# Cloud Bootstrap v1

Agent 可用 Python 3.11+ 从 GitHub 指定发行版安装工程 Skill。执行前取得项目根、仓库、精确 Release Tag、所需 Skill 及版本、写入授权。项目级安装目录为 `.agents/skills/`。

| 受支持的 Pre-release | 可选 Skill |
| --- | --- |
| v3.1.0-rc.1 | git-governance 3.0.0 Stable、embedded-c-module 0.1.0 Preview、embedded-project-init 0.1.0 Preview |
| v3.1.0-rc.2 | 与 RC.1 同名的三个包，embedded-c-module 升为 0.1.1 Preview |
| v3.1.0-rc.3 | RC.2 三包，以及 engineering-workflow 0.1.0 Preview、agent-code-review 0.1.0 Preview |

## 自然语言请求

> 请在这个项目中使用 Cloud Bootstrap，从 Engineering System 的 GitHub v3.1.0-rc.3 获取 engineering-workflow@0.1.0 和 git-governance@3.0.0。我授权将这两包安装到项目级目录。先核对可信来源并预览，再安全安装并报告包内容验证结果。遇到本地变更时保留并报告。

## Agent 执行入口

从经 Owner 批准的源码提交构建候选，输出到独立路径，保留 `.pyz` 和相邻 SHA-256 文件。RC.3 的公开资产是五个 Skill ZIP 和发行清单；017A 的 runner 与 Catalog 通过本任务的候选提交交付。

```text
python scripts/build_bootstrap.py --output dist/017a/cloud-bootstrap-v1.pyz
```

运行候选前，用独立可信的构建记录核对程序摘要。用已批准的固定提交与[可信 Catalog](../../catalog/bootstrap-v1.json) 的原始字节摘要核验安装输入。程序内置 Catalog 副本用于构建追溯，命令行使用 `--catalog-file` 指定已核验副本，或用 `--catalog-ref` 从明确的 40 位提交获取 Catalog。下例是 Agent 可在源码目录外执行的单行预览命令，替换路径和已批准的摘要。

```text
python -I -S -B cloud-bootstrap-v1.pyz --repository Mr-Monologue/universal-git-governance --catalog-file bootstrap-v1.json --catalog-sha256 <可信摘要> --tag v3.1.0-rc.3 --release-channel preview --skill engineering-workflow@0.1.0 --skill git-governance@3.0.0 --project "<项目根>"
```

预览会下载所选包，核对 Release 状态、真实清单、文件大小、摘要、ZIP 路径和逐文件库存。具备写入授权后追加 `--apply`。每包单独写入和验证，已有相同的受管安装可重复执行。本地内容发生修改或遇到未受管安装时先保留现场。批次中断后核对已安装包的回执和目标内容，处理报告中的冲突，再以相同固定输入重试。新版本的升级策略另行授权。

安装后按[项目部署入口](../../templates/workflow/project-deployment.md)检查适用的 AGENTS.md 与编辑器规则，在正确工作树的新会话分别验证原生发现和调用。离线测试以对应发行清单及公开 ZIP 原始字节驱动固定响应，`--fixture-dir` 的输出标记为 SIMULATED。公网下载与原生客户端使用分别记录证据。
