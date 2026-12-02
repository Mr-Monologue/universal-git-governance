# Embedded C Module · Draft / Preview 0.1.0

[Skill 入口](SKILL.md) 提供新建与维护 C/H 模块的工作流。
它附带 [规范](references/C_CODING_STANDARD.md)、[审查清单](references/REVIEW_CHECKLIST.md)、
[决策历史](references/OPEN_DECISIONS.md) 与 [修订背景](references/CHANGE_REVIEW.md)。
Doxygen 强制；11 项默认风格已批准，见规范正文第 16 节。本地 Q01 改动尚待独立版本发布。

既有正式规则优先；无规则时使用已批准默认值；Skill 保持 Draft / Preview。生成器不解析或改写目标项目配置，
其 snake_case 文件名限制不代表所有 API 必须采用该风格；不兼容项目规则时按项目规则手工创建文件。
[风格评审](references/STYLE_DECISION_REVIEW.md) 与 [C/H 对照](references/examples/style-review/README.md)
由 standards 同步为只读副本，以保持决策历史索引的离线链接可用，不新增人工维护源。

## 独立安装

需要时由使用者将完整 `embedded-c-module/` 复制到目标 Agent 支持的技能目录，例如项目的
`.agents/skills/embedded-c-module/`。包含 SKILL.md、README.md、LICENSE、references、assets 和 scripts；
已有同名目录时先比较并处理升级，不直接覆盖。本任务仅在临时目录验证独立副本，不安装到工作项目。
所有文件链接和生成器资源均相对 Skill 目录解析，无需复制 Engineering System 仓库。
支持显式调用的 Agent 可使用 `$embedded-c-module`；其他 Agent 可直接读取 SKILL.md。
先通过一次只读任务确认工具确实加载规则。

## 生成起始文件

Python 3.11+，生成器只用标准库。从 Skill 目录执行，路径有空格时保留引号：

```text
python scripts/new_c_module.py --module adc_scale --output "output folder" --dry-run
python scripts/new_c_module.py --module adc_scale --output "output folder"
```

输出为无业务 API 的配对 C/H 骨架。源文件先包含自己的头文件，再包含标准 `<stddef.h>`，
使尚无业务声明时的翻译单元也可严格编译；实现实际模块后按直接依赖调整。
必须结合需求补充接口、实现及真实 Doxygen 契约，不能把生成结果当作完成的 ADC 驱动。

名称为小写 snake_case（最多 64 个字符），拒绝 C 关键字和 Windows 设备名。
dry-run 仅读取模板、检查冲突并预览路径/内容概要，绝不创建目录或文件。
任一目标存在（包括链接或同名目录）则整体失败；无 `--force`。
通过排他创建保留两个文件，写入异常时关闭句柄并删除本次创建的文件，保留已有文件，
只移除本次创建且仍为空的目录。失败输出明确错误；若回滚也失败，报告残留路径并停止。
这保证可捕获的普通失败回滚，不承诺断电、进程强杀或其他进程同时改写目录时的双文件事务原子性。
退出码：0 成功/预览，2 参数或名称错误，1 文件冲突、读写或回滚失败。

## 项目启用

自然语言示例：“将包含 Q01 工具的已核准 embedded-c-module 包安装到本项目的 .agents/skills，先预览目标并核对版本与清单。为手写 C/H 启用项目入口，保留已有规则。用一个头文件演示格式和文档检查。”

把 [AGENTS.md 片段](assets/agents-c.md) 合并到项目现有入口，按实际安装路径调整。Cursor 可选择将 [项目规则](assets/c-project.mdc) 放入项目的 `.cursor/rules/` 并缩小匹配范围。其他 Agent 可直接读同一个 SKILL.md。安装后用只读请求核对加载来源、采用规则及检查范围；原生发现需要在目标 Agent 中另行验证。

## 只读质量检查

从目标项目根目录运行（Python 3.11+，工具名可通过 PATH 查找）：

```text
python .agents/skills/embedded-c-module/scripts/check_quality.py docs --root . --input src --input include --exclude src/vendor --exclude src/generated
python .agents/skills/embedded-c-module/scripts/check_quality.py format --root . --input src --input include --exclude src/vendor --exclude src/generated
```

两个模式都接受 `--tool` 指定可执行文件。输入和排除项可重复，按工程根解析，目录递归收集 C/H。指定维护范围时排除 HAL、CMSIS、SDK、CubeMX、依赖和构建产物。退出码 0 表示 PASS，1 表示 FAIL，2 表示 NOT RUN 或参数错误。报告列出文件、工具版本、命令和诊断。

**文档。** 工具将选定文件的快照放在私有临时目录，通过 Doxygen 原生诊断及 XML 检查文件头、头文件公开声明、参数名及返回值。以 `EXTRACT_ALL` 获取未文档化对象；重要公开宏应放在公开头文件，选择私有头时先确认适用范围。用 `--doxyfile config/Doxyfile` 可导入 PREDEFINED、MACRO_EXPANSION、EXPAND_ONLY_PREDEF、EXPAND_AS_DEFINED 和 ENABLE_PREPROCESSING。其他设置不导入，输出位置和过滤器由检查器隔离；带 @INCLUDE 的配置需先提供展开的解析配置。按需要对各构建配置分别运行。预处理分支、复杂扩展、匿名类型、成员的物理意义、回调上下文及注释与实现的一致性需另行审查。例如“发送立即返回”的说明应和队列满时的等待路径一起交给代码审查。

**格式。** 每个文件须有工程内祖先目录上的有效配置。工具以文件实际位置调用 clang-format 查询有效样式，再执行 dry-run 和 Werror。按项目配置检查，项目约定由交付报告记录；源文件中的局部格式禁用标记、命名和模块前缀需人工核对。配置仅位于兄弟目录时报告 NOT RUN。所有检查均不改写 C/H 或项目 Doxyfile。

**编辑器显示。** 将 [正体注释配置](assets/comments.settings.json) 的两组规则合并到项目 `.vscode/settings.json`，或工作区文件现有 `settings` 对象。保留已有键、数组项和主题专用规则，将新的注释 TextMate 规则排在已有冲突规则之后。语义 token 的 comment 规则显式取消斜体。在 Cursor / VS Code 分别打开普通注释和 Doxygen 注释，使用 Inspect Editor Tokens and Scopes 核对主题实际使用的 scope 与语义 token。仅在项目级补充匹配项；用户级设置会影响其他工程，勿自动写入。字体、主题和源码注释语法保持项目选择。

## 规范维护与验证

规范正文唯一人工维护源是工程体系仓库的 `standards/embedded-c/C_CODING_STANDARD.md`。
Checklist、待决项和修订说明分别在同一 standards 目录维护；references 全部为只读分发副本。
在工程体系仓库运行 `python scripts/sync_embedded_c_skill.py` 同步，
运行 `python scripts/sync_embedded_c_skill.py --check` 逐字节检查，CI 只用后者。
同步也复制 [LICENSE](LICENSE) 和 [默认格式配置](references/config/.clang-format)，不添加另一份手工规则源。
项目批准采用通用默认值后，可将该配置放到手写源码的共同祖先目录。只验证分发配置时可向 clang-format 传入 `--style=file:<Skill目录>/references/config/.clang-format`；不改写目标项目配置。
独立安装包不需要运行维护同步工具，也不依赖仓库外资源。

轻量验证只检查包结构、frontmatter、链接、模板和副本一致性；不证明业务安全或 Doxygen 全部语义。
修改后执行目标项目批准的编译、测试和 Doxygen，工具缺失报告 NOT RUN。
