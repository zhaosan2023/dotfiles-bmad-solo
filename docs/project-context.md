# Project Context\n\n- **Project Name:** dotfiles-bmad-solo\n- **Primary Purpose:** A quick backup and deployment sync shortcut tool (dotfiles setup with BMAD-Solo support).\n- **Language/Stack:** Shell/Markdown\n- **Architecture:** Local configuration, Git-based sync.\n- **Reference Docs:** Currently stored in project root (e.g., GEMINI.md). Additional reference docs should be placed in `docs/` or `references/` and listed here.

## 2026-10-08：Roo Code 三级生命周期治理与受管部署

- 架构决策见[本任务 ADR](adrs/ADR-20261008-roocode-bmad-v42-lifecycle-and-governance.md:3)，已根据当前用户的人类架构师裁决转正；实施证据及历史授权记录的归档目标为[本任务计划](../specs/tasks/archive/20261102T120208Z-document-closeout/legacy-plans/plan-20261008-roocode-bmad-v42-lifecycle-and-governance.md)。会话标识未知，不编造。
- 规则采用显式计划优先、相关活动计划绑定、归档只读发现与授权恢复的三级路由；默认入口缺失是正常生命周期状态，不自动执行最新归档。实现与阶段验证来源为本任务计划的阶段 1–3 执行记录；不将规则或参考模型视为运行时行为保证。
- 已读取的[模式配置](../bmad-suite-v4/roo/settings/custom_modes.yaml:5)限定分析模式为读取、受限编辑和浏览，不授予终端，编辑路径排除生产文件与本事实基线；工程模式保留终端能力。
- 本轮客户端返回的显式计划配置校验、部署状态诊断及 Git 差异检查均退出 0。部署状态确认 47 个受管文件和 1 个模式目标摘要匹配；此结果不证明当前会话加载，也不证明部署与当前工作树实时同步。
- 本轮[事务复核脚本](../.scratch/legacy-bmad-output-20261102T120208Z/verify-deployment-20261008.py:29)退出 0，确认 49 个事务目标摘要与权限匹配、48 份备份摘要及存储权限匹配，17 项记录为已应用。事务标识为 transaction-4f2bb72068ff4f95a692c03330e4654c，日志 SHA-256 为 68dcd1d2c20725b178351d219b2960b83aac2690701764f2a7b1962baea12054；未执行真实恢复，不保证排除外部并发写入。
- 历史验证溯源：计划阶段 4 记录 19 个隔离分发测试文件共 148 项通过，规则契约另有 20 项通过记录；这些是历史执行记录与当前用户确认，不是本轮重跑结果。
- 验收边界由当前用户于 2026-10-08 明确调整：客户端原生工具拦截委托宿主扩展平台，仓库以已核验的受限模式静态配置及受管部署为交付基线，不要求内部 Agent 自指黑盒探测。阶段 4 据此合格；这不是客户端权限拒绝、配置加载或完整生命周期交互已经验证的声明。
- 受管分发保护第三方资产，使用预检、摘要复核、备份、单文件原子替换及事务记录；不承诺跨目录整体原子性、强制终止后自动恢复或所有 Roo 版本兼容。远程 CI 未由本轮执行。
- 旧 ADR 与旧暂停计划保持独立，本次转正不代表旧任务完成。工作树已有前阶段实现及未跟踪资产；差异检查通过不等于工作树无改动，尚不能声明已提交、推送或最终洁净。

## 2026-11-27：BMAD-Solo V5.1 纯 Vibe 薄路由、独立 XDG 生命周期与无损分片落盘验收

- 架构决策见 [ADR-20261125-v51-pure-vibe-thin-router.md](adrs/ADR-20261125-v51-pure-vibe-thin-router.md)，已在设计上替代 [ADR-20261116](adrs/ADR-20261116-bmad-v5-in-context-push-architecture.md) 的旧通信协议、工具名枚举与工作区注入条款（不追改历史记录），并经用户 `2026-11-27` 指令 `'/bmad-solo 1,2,3'` 正式转正为 `ACCEPTED`；完整任务契约与阶段回执已归档至 [TU-20261119-v5-distill-governance.md](../specs/tasks/archive/20261127T0448Z-TU-20261119-V5-DISTILL-GOVERNANCE-inst-20261119-v5-distill-governance-01/TU-20261119-v5-distill-governance.md)，会话标识 `a6bb27ea-dd64-4ebc-91e5-2492664026a4`。
- **纯 Vibe 零工具名与独立受管架构**：`scripts/distill_v5_kernel.py` 编译生成 3 份零工具名、零底层协议词的受管资产（`dist/v5/bmad-v5-router.md` 18 行 / ~531 tokens / `sha256=3cdc7add1786dfbf...`，相对基线 `bbbbaf4` 与 `2e3ee4d` 均为 0 改动；`dist/v5/skills/ana-solo.md` 57 行 / ~1712 tokens / `sha256=d4aabd199a01c5c9...`；`dist/v5/skills/bmad-solo.md` 57 行 / ~1611 tokens / `sha256=25213abe07a7d05f...`）。`scripts/dispatch_v5.sh` 将受管核心置于 `~/.local/share/bmad-solo/v5/`（含 `manifest.json`、`deploy.lock`、`backups/`、0444 只读 `skills/*.md`），Cline 单一薄入口置于 `~/.cline/rules/bmad-v5-router.md`（0644 兼容 UI 开关），默认零工作区规则注入且硬保护 `~/.gemini/`。
- **本地验证与宿主部署回执**：`KCP-01`（`distill_v5_kernel.py --dry-run`）、`KCP-02`（`tests/test_distill_v5_kernel.py`、`tests/test_dispatch_v5.py`、`tests/test_assemble_v5_context.py` 共 18 项测试含 63/63 正向删正文变异与 22 项反向注毒拦截）、`KCP-03`（`dispatch_v5.sh --help`）、`KCP-06`（编译与路由器双基线 0 改动校验）均退出 `0`；获准执行 `dispatch_v5.sh --deploy`（快照 `20261127T044753Z_555806`）及 `--doctor --workspace /home/veryfd/dotfiles-bmad-solo` 返回 `HEALTHY (exit_code=0)`，全程零触碰 `~/.gemini/`。
- **运行期兼容与真实长文档落盘验收**：
  - `KCP-05`（`aurora2api` 网关首轮探针）：携带 `dist/v5/bmad-v5-router.md` + `inspect_local_doc` 工具发往 `http://127.0.0.1:8080/v1/chat/completions` 返回 `HTTP 200`、`finish_reason: tool_calls`（`model: claude-sonnet-5.5`）；
  - `KCP-07`（真实 Cline Act `Doc-Only Save` 压测）：隔离目录 `/tmp/kcp-07-cline/run-20261127-01/` 以 22,219 Unicode 字符真值源 `Golden-TU.md`（含 6,811 字符超限单节 `S4-A`–`S4-H` 与 45 个稳定 ID）由真实 Cline Act 会话 `1795752584364_4wlht`（`gpt-6.1-sol`）通过 44 次工具调用（25 次 `apply_patch` + 19 次 `read_files`、`terminal_calls_count=0`）无损落盘 22,032 字符（99.16% 逐字保真，YAML 前 215 行及 45/45 ID、8/8 超限子分段 100% 无损，哨兵残留 `0`），`verify_kcp07.py` 返回退出码 `0` 并经跨宿主逐行差异审计验收通过（同步在 `bmad-solo.md` 固化“未清零哨兵前禁纯正文进度播报提前停机”条款）。
- **边界与已知限制**：路径 1（Plan 诚实降级 + Act `Doc-Only Save`）为本架构唯一闭环方案，Cline Plan 是否放行 MCP / Markdown 写入列为后续独立调研；Cline 会话 JSON 日志与目录快照构成可复核行为证据而非 OS 内核级密码学防篡改证明；磁盘部署 `HEALTHY` 不代表客户端热重载状态；工作区既有历史改动（如 `dist/bmad-core.md`）与未跟踪草稿文件受保护保留，未纳入本次提交，亦未自动推送远端分支。
