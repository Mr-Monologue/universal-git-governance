# Cloud-First Agent Onboarding

这是以 GitHub Release 为可追溯分发来源的使用规范，不是新安装器或自动更新服务。
当前固定示例是 [v3.1.0-rc.2 Pre-release](https://github.com/Mr-Monologue/universal-git-governance/releases/tag/v3.1.0-rc.2)。
“正式分发来源”描述来源渠道，不把 Preview 包称为 Stable。来源提交、Skill 版本和状态须分别记录。

## 标准流程

1. 用户以自然语言说明任务、目标项目、允许动作和版本。Agent 读取项目已有规则，判断需要 Git 治理、
   C 模块工作流或工程初始化；只选择所需 Skill，信息不足时确认范围，不因安装授予生成或 Git 写权限。
2. 固定仓库、Release Tag 和 Skill 版本。读取 Release Notes 与 packages.json，核对 repository_version、
   release_tag、release_commit，以及每包 name/version/status/filename/sha256/size_bytes。
   不默认选 latest，不静默从 Preview 切换 Stable 或升级；版本变更须另行授权。
3. 从该 Release 的 HTTPS 资产链接下载 Manifest 和对应 Skill ZIP，避免自动生成的 source ZIP。
   核对下载大小和 SHA-256，并保留来源、提交、Manifest 校验值及安装文件清单。
   哈希证明与清单一致，不是签名或发布者身份认证；同源清单不能抵御源本身被替换。
4. 在独立暂存目录安全检查后解压：拒绝绝对路径、驱动器路径、路径穿越、链接/重解析点、
   设备名、重复或大小写冲突条目；限制解压大小，确认每条解析路径都在暂存根内。
   顶层应为 Skill 名称，保留完整 SKILL.md、LICENSE、references、脚本及模板资源。
5. 预览目标项目 `.agents/skills/<skill-name>/` 写入范围，检查父目录及目标不存在越界链接。
   已有目录先比较清单；相同内容可复用，冲突则停止，不覆盖用户修改、不删除未知文件，
   不自动写入全局 Skill 目录或覆盖项目 AGENTS/其他 Agent 配置。
6. 用户已有明确安装授权时执行匹配范围的完整目录安装，无需让用户手动运行命令行。
   ZIP 安装不是 skill_dist.py 源码受管安装，不伪造 `.skill-dist` 回执；该工具不支持任意外部 ZIP 输入。
7. 分别验证 INSTALLED、DISCOVERED、INVOKED、FUNCTIONALLY_VERIFIED。安装后读取文件可证明文件存在，
   不能替代原生清单发现。记录 Agent 版本、平台、会话与来源。若安装发生在当前会话启动后，
   清单可能未更新：保存现状，新建会话再确认，不宣称通用热加载机制或必然成功。
8. 新会话从真实可用 Skill 元数据确认发现，实际读取对应 SKILL.md/引用后按授权使用。
   工程生成与模块开发仍需范围明确，先 dry-run；验收输出真实结果和 NOT RUN，不用退出 0 代替行为证据。

任务选择是 Agent 根据用户任务和 Skill 描述作出的判断，并非 Engineering System 已实现统一自动路由。
本体系没有经验证的自动发现最新版、自动更新或跨全部 Agent 兼容能力。
Cursor 试点的会话边界与已验证范围见 [验收记录](cursor-native-acceptance.md)。

## Preview、Stable 与回滚

git-governance 保持 Stable 3.0.0；embedded-c-module 为 0.1.1 Preview，embedded-project-init 为 0.1.0 Preview。
Preview 用于明确接受限制的试点，版本固定、保留备份；不能因为聚合 RC 可下载就承诺生产稳定性。
Stable 也不豁免目标项目政策和验证。具体升级、迁移及发布均需单独批准。
安装前备份旧目录及清单并验证可恢复；失败保留现场，仅经授权恢复备份或移除已确认本次新增文件。
不清理未知文件，不假定无备份内容可恢复，不以删除冲突来绕过保护。

## 可直接复制的自然语言请求

> 请先询问并确认我的目标项目路径及任务范围，读取项目已有规范。根据任务选择需要的
> Git Governance、Embedded C Module 或 Embedded Project Init Skill。
> 我授权你从 https://github.com/Mr-Monologue/universal-git-governance/releases/tag/v3.1.0-rc.2
> 下载 packages.json 和所需 Skill ZIP；固定该版本，接受两个 Embedded Skill 的 Preview 状态，
> 不自动选择最新版或更新。请核对 Manifest 的提交、版本、大小、SHA-256 和 ZIP 路径安全，
> 预览后仅将完整目录安装到已确认项目的 .agents/skills/，保留许可证与安装清单。
> 已有内容相同可复用；存在冲突立即停止，不覆盖、不修改全局配置，不要求我手动执行安装命令。
> 安装后分别报告安装、原生发现、实际读取及功能验证状态。若当前会话未发现，请提示我新建会话再验证，
> 不把文件读取当成原生发现。此次只授权安装和只读验收，不授权工程生成、Git 写操作或发布。

安装完成后，用户可另行指定业务目标及生成权限；不自动转入开发。
返回 [分发手册](agent-skills-distribution.md)。
