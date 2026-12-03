# v3.1.0-rc.2 · 嵌入式 C 质量检查

embedded-c-module 从 0.1.0 升至 0.1.1 Preview。git-governance 为 3.0.0 Stable，embedded-project-init 为 0.1.0 Preview。Embedded C 规范独立保留 Draft 0.1.0。

创建或修改 C/H 前先确认语言版本、手写范围、生成区和项目覆盖规则。交付前用包内 check_quality.py 分别运行 docs 和 format。文档模式用隔离源码快照、Doxygen 诊断与 XML 检查公开契约。格式模式逐文件定位有效 clang-format 配置，执行只读格式检查。包内提供 AGENTS.md 片段、Cursor 项目规则及正体注释模板。

固定本仓库 Release v3.1.0-rc.2。下载 packages.json 与对应 Skill ZIP，并核对清单绑定的候选提交、大小和 SHA-256。已有项目可向 Agent 请求升级，详见 [独立包使用与升级说明](../skills/embedded-c-module/README.md)。

### 验收边界与维护队列

脚本检查结构及工具诊断。语义、MISRA 合规、功能安全及硬件运行正确性均需独立验证。Task 016 的 Cursor 试点保留 USER_REPORTED 等级。0.1.1 原生功能和 IDE 实际渲染待验收。

| 编号 | 来源与实际影响 | 处理方向 |
|---|---|---|
| Q-B001 | Q01 未取得 Cursor 注释渲染证据 | 用普通中文与 Doxygen 注释核对可见字形 |
| Q-B002 | VS Code 主题及语义 token 可覆盖 TextMate | 用 token inspector 对照实际项目主题 |
| Q-B003 | Doxygen 仅解析当前预处理分支 | 选代表性构建变体核对宏和声明 |
| Q-B004 | 带 @INCLUDE 的 Doxyfile 需要展开 | 验证嵌套配置的作用域及安全导入边界 |
| Q-B005 | 文档结构通过仍可能错误描述阻塞、单位或生命周期 | 收集接口与实现不一致的最小语义审查样本 |
| Q-B006 | 旧 Cursor 试点不能验证 0.1.1 原生功能 | 在新会话记录发现、调用及输出 |
| Q-B007 | 历史项目可能有本地修改和不同格式约定 | 试点按变更范围启用、保留覆盖和验证回滚 |
