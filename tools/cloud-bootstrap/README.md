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

## 项目版本锁与更新发现

已有项目可以直接向 Agent 提出以下请求。

- “盘点这个项目现有的 Skill 和安装收据，告诉我哪些文件有本地修改、哪些发行版本与现有文件相符。”
- “只为我选择的三个 Skill 预览 RC.2 版本锁，采用只提示更新策略。先给我看锁定内容。”Owner 明确批准后，再写入同一基线。
- “从可信仓库检查这些 Skill 有没有实际更新，并另外列出新出现的可选 Skill。保留当前安装和项目规则。”

Agent 使用同一个 Bootstrap 入口，每次提供项目根目录、可信仓库、本地 Catalog 文件及独立取得的批准摘要。项目动作使用 `--project-action`，默认只读。

| 动作 | 参数与结果 |
| --- | --- |
| `inventory` | 读取项目锁、安装树和收据，逐文件比对。遇到相同公开内容时列出全部匹配 Tag。可用 `--user-skills` 指定已知的用户级 Skill 目录，以核对同名目录是否实际存在。 |
| `lock` | 必须给出 `--tag`，每个批准项使用 `--skill 名称@精确版本`。预览返回拟写入的锁；显式写入授权对应 `--apply`。后续批准部分包重设基线时保留其他锁定项。 |
| `updates` | 按锁中的策略检查云端，结果独立于本地完整性。允许范围内的新包列入 `new_skills`，同版本摘要变化列入 `conflicts`，未纳入 Catalog 的 Tag 单列。网络或信任核验失败时查看 `cloud.status` 和原因。 |

例如，Agent 可以使用以下参数预览一次锁定，或使用相同的公共参数查询更新。

```text
--project-action lock --tag v3.1.0-rc.2 --skill embedded-c-module@0.1.1 --update-policy notify --allow-release-channel preview --allow-skill-channel preview --rule AGENTS.md
--project-action updates
```

版本控制应纳入项目批准的 `.agents/skills.lock.json`。Schema v1 保存仓库、每个 Skill 的版本、单包渠道、聚合 Tag、发行提交和 ZIP SHA-256，以及项目规则相对路径与更新策略。聚合渠道和单包渠道分别设置；新锁的默认策略 `fixed` 保持固定基线，`notify` 只查询。重复生成相同批准内容会得到相同字节。未知 Schema 或与固定发行记录不符的锁需要人工核对。

JSON 输出中，`local` 表示实际文件、收据及已有锁，`lock_action` 给出本次预览或写入结果，`cloud` 给出独立的查询状态。读取本地结果无须联网。运行时发现与调用需要客户端会话证据，本工具输出 `runtime_evidence` 标明检查边界。项目规则入口只核对文件存在；是否启用仍由客户端验证。

如果项目允许的聚合渠道出现尚无可信清单的公开发行，而已验证发行里没有更新，云端状态为 `UNKNOWN`。查看 `checked_releases` 和 `unverified_releases` 可以区分两组发行。渠道之外的公开 Tag 也可列出，项目不会据此改变已批准的版本。
