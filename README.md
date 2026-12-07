# dotfiles-bmad-solo

[![V4 Version](https://img.shields.io/badge/V4-v4.3-blue.svg)](bmad-suite-v4/VERSION)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

`dotfiles-bmad-solo` 同时维护 V4 工程套件与面向第三方 API 适配的 BMAD-Solo V5 Agent Skill 方法论。当前 `feat/v5-in-context-push` 分支围绕独立 XDG 受管核心与 Cline 单一薄路由持续优化。V5 不限定为多 Agent 方法论；它的 L1 纯 Vibe 内核保持宿主无关，不绑定工具名或传输格式。

## BMAD-Solo V5.1/V5.2（`feat/v5-in-context-push`）

V5 是面向第三方 API 适配的 Agent Skill 方法论，采用 Plan/Act 职责分离和按需加载的薄路由。其架构决策见 [ADR-20261125](docs/adrs/ADR-20261125-v51-pure-vibe-thin-router.md)，状态为 `ACCEPTED`。

### 受管部署与入口

V5 使用独立于 V4 的 XDG 受管核心。部署和生命周期操作由 [`scripts/dispatch_v5.sh`](scripts/dispatch_v5.sh) 提供：

```bash
scripts/dispatch_v5.sh --deploy
scripts/dispatch_v5.sh --test
scripts/dispatch_v5.sh --doctor --workspace <path>
scripts/dispatch_v5.sh --status
scripts/dispatch_v5.sh --rollback
scripts/dispatch_v5.sh --uninstall
```

受管核心位于 `~/.local/share/bmad-solo/v5/`，包含只读权限 `0444` 的 `skills/ana-solo.md` 与 `skills/bmad-solo.md`，以及部署清单 `manifest.json`、部署锁 `deploy.lock` 和备份目录 `backups/`。

Cline 使用单一薄路由 `~/.cline/rules/bmad-v5-router.md`，文件权限为 `0644`，兼容 Cline 的 UI 开关。默认部署不向工作区注入规则，并硬保护 `~/.gemini/`。`--doctor` 还会扫描并拦截 `~/.cline/skills/` 下与 BMAD 同名的冲突技能。

### 适配状态与边界

- **Cline：** 当前已在仓库受管落地，本地单测与 `scripts/dispatch_v5.sh --doctor` 返回 `HEALTHY`。KCP-07 已通过真实 Cline Act 压测验证无损分片落盘。磁盘状态 `HEALTHY` 不代表客户端已热重载；Plan 写入边界与宿主内核级防篡改不在当前承诺内。
- **Pi：** 目前仅限本机侧实验性配置，尚未纳入仓库统一受管脚本；不代表已完成仓库端到端验收。
- **后续方向：** 规划对接自定义 Agent Harness 前端配置，并以可选 L2 Add-ons 形式按需集成外挂多模型评审与编码辅助工作流。此类扩展不得破坏 L1 纯 Vibe 内核零工具名约束。

## V4 分发（仅适用于 V4，与 V5 独立，不部署或管理 V5）

本节中的 `install.sh`、`bs.sh`、Roo 配置、`bmad-suite-v4/` 和 V4 职责入口均仅适用于 V4；它们与 V5 相互独立，不部署或管理 V5。

V4 分发的唯一来源是 [`bmad-suite-v4/`](bmad-suite-v4/)，发布版本由 [`VERSION`](bmad-suite-v4/VERSION) 声明。V4 发布使用 v4.3、v4.4 等两段版本号。历史标签和回执不改写；本地版本声明不等于远端已发布。

[`install.sh`](install.sh) 与 [`bs.sh`](bs.sh) 是 V4 安装和分发入口。它们只处理 V4 资产，不回退到其他版本或目录。已有部署需通过所有权、摘要和 V4 身份核验；未知、退役或被修改的受管资产会阻止操作，显式指定 V4 参数也不能绕过保护。

### 安装前提与部署操作

V4 操作应在审查过的仓库根目录执行。默认部署会写入当前用户的全局配置；运行真实部署、更新或卸载前，应确认目标与授权。安装入口拒绝在已有安装仓库存在未提交改动或缺少本地主分支时继续，不会自动丢弃改动。

V4 需要 Bash、Git、GNU `timeout`、Python 3.10 或更高版本、可用的 `fcntl` 和 PyYAML。安装与部署入口会在相应操作前检查依赖；缺失或探测失败时停止，不联网安装包，也不修改 Python 环境。帮助和非法参数无需依赖检查。

```bash
# 只读迁移预检
timeout 30s bash bs.sh --preflight < /dev/null

# 只读部署预检
timeout 30s bash bs.sh --dry-run < /dev/null

# 获准后分发 V4
timeout 30s bash bs.sh < /dev/null

# 查看受管状态
timeout 15s bash bs.sh --status < /dev/null

# 预览更新或卸载
timeout 30s bash bs.sh --dry-run --update < /dev/null
timeout 30s bash bs.sh --dry-run --uninstall < /dev/null
```

V4 更新要求干净工作树并仅允许快进。已有部署身份须在网络访问和分支切换前核验；部署入口核验目标版本与来源后执行相应操作。旧版本不作为降级目标，V4 部署不支持旧版本回切或双活。

### 资产保护与目标范围

V4 部署使用受管资产检查、原字节备份、单文件原子替换、单写者锁和提交前复核。多目标处理不是跨目录整体原子提交。首次遇到同路径文件或同标识模式冲突时不会自动接管；未知资产不会因与来源相同而自动成为受管资产。未完成事务、恢复受阻或强制终止后，应先审查日志、备份和当前文件，不要删除状态目录以绕过保护。

目标发现仅覆盖部署逻辑定义的 IDE 存储和本机配置布局，不扫描整个用户目录、不创建缺失候选，也不从 Gemini 插件镜像推断有效 IDE 模式。显式 Roo 模式目标相对于部署根目录；重复路径、越界路径、链接及损坏配置由受管入口检查。显式目标不会绕过资产保护。

V4 的技能快照门禁在相应部署检查中验证技能入口、必需文档和本地引用；静态完整性不证明宿主已经加载技能或模型已经调用技能。部署成功也不等于权限配置已生效、Roo 已加载规则或运行时行为已通过验收。需确认实际 IDE、扩展宿主与 Roo 版本，并按目标环境执行重新加载和交互验证。

V4 可选的 Cline 技能副本位于 `.cline/skills/`，属于 V4 分发资产，与 V5 的单一薄路由 `~/.cline/rules/bmad-v5-router.md` 不同。存在 BMAD 同名技能时，V5 的 `--doctor` 会将其作为冲突检查项；不得将 V4 副本视为 V5 安装或管理的组成部分。

### V4 职责入口

V4 的分析与工程职责入口位于 `bmad-suite-v4/skills/`。分析能力用于证据分层、方案比较与反向审查；文档结晶须获准并按项目文档治理路径进行；工程能力消费明确需求或获准计划，按任务范围实施并执行相关验证。普通只读咨询仅在会话中交付，不自动写入文件或运行验证。

验证类型由任务场景和实际影响范围决定：算法工作核验相关算法约束；结构性工作核验接口与跨层依赖；缺陷修复执行覆盖受影响路径的最小充分回归；运维工作检查相关差异与配置语法。必需验证未通过或缺少必要运行时证据时，不应登记完成或推进依赖。保存结晶文档不自动授予工程实施、部署、提交、推送或架构转正授权。

## 开源协议

本项目基于 [MIT License](LICENSE) 开源，版权归属于 [zhaosan2023](https://github.com/zhaosan2023)。
