---
schema_version: "1.0-draft"
task_id: "TU-20261119-V5-DISTILL-GOVERNANCE"
instance_id: "inst-20261119-v5-distill-governance-01"
contract_version: "3"
candidate_version: null
status: COMPLETED
session_id: "a6bb27ea-dd64-4ebc-91e5-2492664026a4"
scenario: structural
impact_tier: M
parent_objective:
  objective_id: "OBJ-20261119-V5-DISTILL-GOVERNANCE"
  expected_result: "完成 dotfiles-bmad-solo V5.1 纯 Vibe 零工具名宿主治理与独立受管生命周期落地：核心方法论安装于非自动发现目录 ~/.local/share/bmad-solo/v5/，优先以单一薄入口 ~/.cline/rules/bmad-v5-router.md 适配 Cline（100% 物理隔离 ~/.gemini/ V4，工作区零注入），实现 manifest.json 精确卸载与明确四态 --doctor 健康检查，彻底消除与 aurora2api <tool_call> 协议冲突并通过隔离全生命周期测试与网关首轮兼容验证"
  source_ref: "docs/analysis/ANALYSIS-20261119-aurora2api-tool-loop-compiler.md + 2026-11-25 用户需求修订与 DM/DR 最终裁决确认"
inputs:
  - "docs/analysis/ANALYSIS-20261119-aurora2api-tool-loop-compiler.md"
  - "docs/adrs/ADR-20261023-cline-native-plan-act-and-backpressure.md"
  - "bmad-suite-v4/cline/templates/bmad-router.md"
  - "bmad-suite-v4/roo/settings/custom_modes.yaml"
  - "bmad-suite-v4/skills/ana-solo/SKILL.md"
  - "bmad-suite-v4/skills/bmad/SKILL.md"
  - "scripts/distill_v5_kernel.py"
  - "scripts/assemble_v5_context.py"
  - "scripts/dispatch_v5.sh"
  - "scripts/deploy_managed.py"
  - "specs/governance/00-governance-index.md"
  - "specs/governance/02-task-unit-schema.md"
  - "specs/governance/05-host-adaptation.md"
  - "specs/governance/v5-context-manifest.yaml"
  - "specs/tasks/TU-20261119-aurora2api-tool-loop-compiler.md"
  - "/home/veryfd/project/aurora2api/internal/api/chat.go (只读协议基线参考，禁止修改)"
  - "/home/veryfd/project/aurora2api/internal/upstream/studioglobal/payload.go (只读协议基线参考，禁止修改)"
cs_specification:
  scope: >
    在 /home/veryfd/dotfiles-bmad-solo 中实现并验证 V5.1（纯 Vibe、零工具名、宿主无关核心、Cline 优先试点、可完美卸载与明确体检）全套本地资产与隔离验证：
    1. 编译蒸馏重构（scripts/distill_v5_kernel.py -> 本地产物 dist/v5/）：
       - 生成 3 份纯 Vibe、零工具名、零底层协议词的受管资产：
         a) dist/v5/bmad-v5-router.md（~400 Tokens 极简全局薄路由：按宿主模式分流 Plan -> ana-solo.md、Act -> bmad-solo.md；绝对路径指向 ~/.local/share/bmad-solo/v5/skills/*.md；禁止模型在对话中创建或修改任何 .clinerules / .cline/rules/ / ~/.cline/rules/ 文件；采用能力自适应纯 Vibe 契约，不耦合特定 Agent/MCP）；
         b) dist/v5/skills/ana-solo.md（Plan 阶段方法论：三遍阅读、证据分层、DM/DR；允许读取 Linux $USER 权限任意指定路径且披露不绕过宿主审批；纯咨询仅会话交付；获准结晶仅写目标项目文档治理路径 docs/analysis/、docs/adrs/[PROPOSED]、specs/tasks/TU-*.md，绝不碰生产代码、基线与终端；若宿主 Plan 模式无写能力则诚实说明并在会话输出完整正文）；
         c) dist/v5/skills/bmad-solo.md（Act 阶段方法论：消费明确需求或获准结晶方案；仅在存在 specs/tasks/_active.md 的仓库核验指针，普通仓库不误阻塞；五条终端执行不变量纯 Vibe 表达、四类场景安全阀、真实回执与 2 次同根因熔断）；
    2. 细粒度双向断言与删正文/注毒变异测试（tests/test_distill_v5_kernel.py）：
       - 拆解 REQUIRED_CLAUSES 逐条独立校验 3 份产物正文（无宽泛 | 逃逸）；
       - 升级 FORBIDDEN_CLAUSES 拦截全部已枚举具体工具名（含尖括号/反引号/裸名）与 XML/JSON/Native Tools/网关后缀协议词；
       - 实现删正文与注毒负向变异测试；
    3. 独立受管生命周期与完美卸载/四态健康检查（scripts/dispatch_v5.sh 及配套管理逻辑）：
       - 采用独立 XDG 受管核心根 <HOME>/.local/share/bmad-solo/v5/（含 manifest.json、deploy.lock、backups/、skills/*.md [0444 只读]），排他锁彻底移出 ~/.cline/；
       - Cline 单一薄入口 <HOME>/.cline/rules/bmad-v5-router.md（0644 保证 Cline UI 开关可用）；绝不向任何业务仓库注入 .cline/rules/*；硬编码拒绝读写 <HOME>/.gemini/；
       - 实现 --uninstall：基于 manifest.json 校验正文 SHA-256（去 frontmatter）后精确移除所有受管文件与空目录，用户手工改过的文件拒删报警（除非显式 --force），不碰第三方文件、业务仓库与 ~/.gemini/；
       - 实现 --doctor [--workspace <path>]：明确输出唯一裁决 HEALTHY(0) / DEGRADED(0) / UNINSTALLED(0) / BROKEN(1) / CONFLICT(2)，分离检测 Cline UI 开关态（disabled frontmatter）与正文 SHA-256 完整性，扫描全局 ~/.cline/rules/、~/.cline/skills/ 及目标工作区 .clinerules / .cline/rules/* / .cline/skills/* 中的 V4/V5 混杂与历史僵尸残留；
       - 支持隔离根目录参数（如 --home-dir <tmp>），供自动化测试全量演练安装/体检/开关切换/篡改检测/冲突检测/回滚/卸载，零触碰真实用户家目录；
    4. 伴随旧资产清理：清理 scripts/assemble_v5_context.py 与 specs/governance/v5-context-manifest.yaml 中的硬编码工具名与 text_xml_bridge 残留（并将工作区规则注入明确标为非默认可选/已停用路径）；
    5. 隔离验收与网关兼容验证：创建并运行 tests/test_dispatch_v5.py 与 tests/test_distill_v5_kernel.py 及既有 tests/test_assemble_v5_context.py；在获准前提下执行 1 次携带新版 dist/v5/bmad-v5-router.md + tools 的 aurora2api 首轮探针验证。
  excludes:
    - "修改、测试或部署 /home/veryfd/project/aurora2api 网关代码、容器或删除其工作区历史文件"
    - "触碰、读取写入或修改 ~/.gemini/ 下的任何 Antigravity-Gemini V4 生产资产"
    - "未经二次明确确认，向真实 ~/.cline/rules/ 或 ~/.local/share/bmad-solo/v5/ 写入、覆盖或卸载任何文件"
    - "在 V5.1 规则正文或薄链接技能中保留任何具体工具名或底层传输格式（XML/JSON/Native Tools/网关后缀）指令"
    - "向任何业务项目注入 .cline/rules/active-context.md 或 .cline/rules/bmad-core.md"
    - "为特定 Agent 单独开发专属 MCP 或绑定 Roo 专用配置"
    - "宣称 Cline 运行时已物理加载生效或 Plan 模式绕过客户端硬权限"
    - "修改 docs/project-context.md 事实基线或篡改已接受的历史 ADR 正文"
    - "自动提交、推送 Git 分支或清理无关未跟踪改动"
  outputs:
    - "scripts/distill_v5_kernel.py"
    - "dist/v5/bmad-v5-router.md"
    - "dist/v5/skills/ana-solo.md"
    - "dist/v5/skills/bmad-solo.md"
    - "scripts/dispatch_v5.sh"
    - "scripts/assemble_v5_context.py"
    - "specs/governance/v5-context-manifest.yaml"
    - "tests/test_distill_v5_kernel.py"
    - "tests/test_dispatch_v5.py"
    - "specs/tasks/TU-20261119-v5-distill-governance.md"
  acceptance_criteria:
    - "CRIT-01: 【纯 Vibe 零工具名与零协议冲突】dist/v5/ 全部 3 份产物、scripts/distill_v5_kernel.py、scripts/assemble_v5_context.py 与 specs/governance/v5-context-manifest.yaml 零具体工具名、零 XML/JSON 传输禁令、零网关后缀耦合，与 aurora2api <tool_call> 协议零冲突。"
    - "CRIT-02: 【Plan/Act 薄链接隔离与读写路径完整】薄路由仅指向 ~/.local/share/bmad-solo/v5/skills/{ana-solo,bmad-solo}.md；清晰界定 $USER 任意路径可读、Plan 仅写文档治理路径且不碰代码/终端（含能力缺失诚实降级）、Act 仅在有 specs/tasks/_active.md 的仓库校验指针、禁止模型自改规则文件。"
    - "CRIT-03: 【细粒度双向断言与变异测试】tests/test_distill_v5_kernel.py 覆盖全部独立正向条款、全部已枚举工具名/协议词反向拦截及删正文/注毒变异测试，退出码为 0。"
    - "CRIT-04: 【独立受管核心、完美卸载与四态健康检查】tests/test_dispatch_v5.py 在隔离临时 HOME 中完整验证：deploy -> doctor HEALTHY(0) -> skills 0444 & router 0644 -> Cline UI disabled:true 切换不误报篡改(DEGRADED 0) -> 正文篡改检出(BROKEN 1) -> V4/V5 多启用规则冲突检出(CONFLICT 2) -> ~/.gemini/ 写保护拒绝 -> --uninstall 零残留清理 -> doctor UNINSTALLED(0)，且全程零触碰真实家目录。"
    - "CRIT-05: 【本地产物隔离与范围纯净】dist/v5/ 产物与生成器一致；真实 ~/.cline/rules/、~/.local/share/bmad-solo/v5/ 与 ~/.gemini/ 未被本阶段修改；改动严格限定在 dotfiles-bmad-solo 获准文件。"
    - "CRIT-06: 【网关首轮兼容实测】向运行中 aurora2api 发送携带新版 dist/v5/bmad-v5-router.md + 标准 tools 的首轮请求，取得真实退出码 0 回执，验证正常产出 tool_calls 与 finish_reason=tool_calls（若网关未运行则如实标记 BLOCKED/UNKNOWN，不编造通过）。"
    - "CRIT-07: 【红军 P1/P2 规则加固、正反断言与 Manifest 同步】在保持 dist/v5/bmad-v5-router.md 零改动（<=600 tokens）及零工具名/零协议词红线的前提下，将 2026-11-26 红军 7 项 P1 + 3 项 P2（递归二级分拆、全文件唯一哨兵与局部回读、写前冻结 ID 与写后逐 ID 语义对账、棕地来源退路、同一根因最多 1 次生成器修订、统一 Plan/Act PBT 触发谓词、整次入参留余量软提示、职责优先级及 Doc-Only 显式授权范围校准、BMAD 字段作用域收敛）拆短句精炼落入 scripts/distill_v5_kernel.py 与 dist/v5/skills/{ana-solo,bmad-solo}.md；tests/test_distill_v5_kernel.py 补齐 edit_file/str_replace/代码标记 editor 反向拦截与注毒变异用例并全部退出码 0；同步更新 specs/governance/v5-context-manifest.yaml 职责描述且通过零禁用词回归。"
    - "CRIT-08: 【真实 Cline 6,000 字长 TU 无损分片落盘与 Pi/独立验收】在隔离测试工作区中，以真实 Cline 新开短会话将一份超过单次写入限制、含超限单节与约 20 项 KCP 及稳定 ID 的长 TU 草案无损落盘（严禁删减契约、严禁使用终端或临时脚本补写）；由 Pi 及独立审查对照写前源文核验：零超限回退、全部唯一哨兵恰好消费一次且零残留、AC/KCP/排除项逐 ID 语义对账无遗漏与未授权模糊合并、YAML 可解析且检查项完整。未执行或被阻止前保持 BLOCKED/UNKNOWN，不以静态测试或 --doctor 替代。"
kcp_verification:
  environment_ref: "Linux / Python 3.11 / bash"
  checks:
    - check_id: KCP-01
      criterion_refs: [CRIT-01, CRIT-02]
      required: true
      verification_type: unit_test
      command: "python3 scripts/distill_v5_kernel.py --dry-run < /dev/null"
      command_status: AVAILABLE
      cwd: "/home/veryfd/dotfiles-bmad-solo"
      timeout_seconds: 30
    - check_id: KCP-02
      criterion_refs: [CRIT-01, CRIT-02, CRIT-03, CRIT-04, CRIT-07]
      required: true
      verification_type: unit_test
      command: "python3 -m unittest -v tests/test_distill_v5_kernel.py tests/test_dispatch_v5.py tests/test_assemble_v5_context.py < /dev/null"
      command_status: AVAILABLE
      cwd: "/home/veryfd/dotfiles-bmad-solo"
      timeout_seconds: 30
    - check_id: KCP-03
      criterion_refs: [CRIT-04, CRIT-05]
      required: true
      verification_type: config_syntax
      command: "bash scripts/dispatch_v5.sh --help < /dev/null"
      command_status: AVAILABLE
      cwd: "/home/veryfd/dotfiles-bmad-solo"
      timeout_seconds: 15
    - check_id: KCP-04
      criterion_refs: [CRIT-05, CRIT-07]
      required: true
      verification_type: diff_cleanliness
      command: "git status --porcelain < /dev/null"
      command_status: AVAILABLE
      cwd: "/home/veryfd/dotfiles-bmad-solo"
      timeout_seconds: 15
    - check_id: KCP-05
      criterion_refs: [CRIT-06]
      required: true
      verification_type: unit_test
      command: "向运行中 http://127.0.0.1:8080/v1/chat/completions 发送携带 dist/v5/bmad-v5-router.md + inspect_local_doc tools 的首轮请求（timeout 30s），断言 HTTP 200 与 finish_reason=tool_calls"
      command_status: AVAILABLE
      cwd: "/home/veryfd/dotfiles-bmad-solo"
      timeout_seconds: 30
    - check_id: KCP-06
      criterion_refs: [CRIT-07]
      required: true
      verification_type: unit_test
      command: "python3 scripts/distill_v5_kernel.py < /dev/null && git --no-pager diff --stat bbbbaf4 -- dist/v5/bmad-v5-router.md < /dev/null && git --no-pager diff --stat 2e3ee4d -- dist/v5/bmad-v5-router.md < /dev/null"
      command_status: AVAILABLE
      cwd: "/home/veryfd/dotfiles-bmad-solo"
      timeout_seconds: 30
    - check_id: KCP-07
      criterion_refs: [CRIT-08]
      required: true
      verification_type: unit_test
      command: "python3 /tmp/kcp-07-cline/run-20261127-01/evidence/verify_kcp07.py --cline-session /tmp/kcp-07-cline/run-20261127-01/evidence/cline-session-1795752584364_4wlht.messages.json --json < /dev/null"
      command_status: AVAILABLE
      cwd: "/home/veryfd/dotfiles-bmad-solo"
      timeout_seconds: 30
sod_review:
  responsible_actor: "cline-act-session-1795752584364_4wlht + bmad-solo-engineer"
  supervisor_actor: "antigravity-independent-auditor (cross-host full diff & KCP-07 trace review; user accepted via '/bmad-solo 1,2,3')"
  review_required: true
  minimum_independence: separate_actor
  review_ref: "/tmp/kcp-07-cline/run-20261127-01/evidence/kcp07-mechanical-receipt.json + TU §8 完工验收回执"
  authority_source_ref: "2026-11-27 用户指令：'/bmad-solo 1,2,3'"
  approval_scope: full_closeout_promotion_baseline_archive_and_commit
gate_status:
  authority_kind: platform
  authority_ref: "2026-11-27 用户指令 '/bmad-solo 1,2,3' 批准全量收口（无程序控制器防篡改保证，以真实平台命令回执与独立审查为准）"
  snapshot_contract_version: "3"
  snapshot_candidate_version: "v5.1-20261127-final"
  cs: PASS
  sr: APPROVED
  accepted: true
  observed_at: "2026-11-27T04:47:53Z"
authorization:
  source_ref: "2026-11-25 '/ana-solo 1,2'；2026-11-26 增补授权；2026-11-27 用户拍板 U1–U5（'/bmad-solo U3+U5 同意'）及最终收口授权 '/bmad-solo 1,2,3'（批准禁中途停机加固、全量 KCP-01..07 实测、本机重装、ADR-20261125 转正、docs/project-context.md 事实登记、TU 归档与定向 Git 提交，不推送远端、不触碰 ~/.gemini/ 与既有未提交/未跟踪文件）"
  allowed_paths:
    - "scripts/distill_v5_kernel.py"
    - "scripts/dispatch_v5.sh"
    - "scripts/assemble_v5_context.py"
    - "specs/governance/v5-context-manifest.yaml"
    - "dist/v5/"
    - "tests/test_distill_v5_kernel.py"
    - "tests/test_dispatch_v5.py"
    - "tests/test_assemble_v5_context.py"
    - "docs/adrs/ADR-20261125-v51-pure-vibe-thin-router.md"
    - "docs/project-context.md"
    - "specs/tasks/_active.md"
    - "specs/tasks/TU-20261119-v5-distill-governance.md"
    - "specs/tasks/archive/"
  allowed_operations: ["read", "edit", "create", "test_local_isolated", "host_deploy_managed", "promote_adr", "update_project_context", "archive_tu", "git_commit_scoped"]
  phase: "COMPLETED_AND_ARCHIVED"
  real_host_install_allowed: true
  promotion_allowed: true
  archival_allowed: true
requires_adr: true
adr_file: "docs/adrs/ADR-20261125-v51-pure-vibe-thin-router.md"
---

# TU-20261119-V5-DISTILL-GOVERNANCE：V5.1 纯 Vibe 薄链接治理与独立受管生命周期

- **任务标识**：`TU-20261119-V5-DISTILL-GOVERNANCE`
- **契约版本**：`v3`（2026-11-25 吸纳全部 DM + DR 最终裁决并解锁 `READY`；已绑定架构提案 [ADR-20261125-v51-pure-vibe-thin-router.md](file:///home/veryfd/dotfiles-bmad-solo/docs/adrs/ADR-20261125-v51-pure-vibe-thin-router.md)）
- **当前状态**：`COMPLETED`（2026-11-27 全部必需门禁 `KCP-01`–`KCP-07` 实测通过、完成抗中途纯正文停机加固与本机 `HEALTHY(0)` 重装、经跨宿主独立审查验收并获用户 `'/bmad-solo 1,2,3'` 批准 ADR 转正、事实登记、归档与定向提交）
- **场景**：`structural`
- **影响级别**：`M`
- **历史来源**：[ANALYSIS-20261119-aurora2api-tool-loop-compiler.md](file:///home/veryfd/dotfiles-bmad-solo/docs/analysis/ANALYSIS-20261119-aurora2api-tool-loop-compiler.md)（原始会话 `c7af13a9-8627-487d-995d-3256c0edc997`）
- **最终裁决来源**：2026-11-25 `/ana-solo` 跨仓库取证、Anthropic Advanced Tool Use 边界审计及三门禁 DM + DR 决策（会话 `5b7d8929-8847-4221-afcb-69890d9cc80c`）
- **目标工作区**：`/home/veryfd/dotfiles-bmad-solo`
- **计划绑定**：本 Task Unit 的“执行阶段”章节

---

## 1. 最终 DM + DR 架构裁决记录（已锁定）

### 1.1 工具/MCP 与方法论的严格分层边界
1. **API 网关层（`aurora2api`）**：独占 `<tool_call>{...}</tool_call>` 协议编译、定界解析与流式生命周期；本任务绝不修改网关代码。
2. **Agent + 上游 Model**：直接基于客户端暴露的 Tool Schema 协商选择工具与 MCP 工具；dotfiles-V5.1 **不区分 Agent、零 MCP 耦合、不做工具/MCP 优选引导**。
3. **dotfiles-V5.1 方法论层**：通过**极致做减法**（零工具名、零传输协议词、极简常驻薄路由 + 按 Plan/Act 冷加载）释放首轮上下文注意力，仅以纯 Vibe 语言定义模式职责、读写路径边界、证据纪律与背压熔断。

### 1.2 三大硬门禁（G1–G3）与最终选型（DM 裁决：`RECOMMENDED`）
- **G1（完美卸载 + 清晰健康度）**：必须有 `manifest.json` 驱动的零残留精确卸载与明确四态健康检查（`HEALTHY` / `DEGRADED` / `CONFLICT` / `BROKEN` / `UNINSTALLED`）。
- **G2（免受 Cline 自加载/模型自配置污染，杜绝 V4/V5 混杂）**：现场取证证实 `aurora2api` 曾同时存在 5 份 V4/V5 混杂规则，且 Cline 存在 `Skills` 自动扫描目录。
- **G3（物理隔离 Gemini V4，先优先 Cline 试点跑稳）**：Antigravity-Gemini V4 运行顺畅，严禁触碰 `~/.gemini/`。

**被否候选**：
- ❌ `~/.gemini/config/plugins/bmad-suite/skills/`（违反 G3，污染 Gemini V4）；
- ❌ `~/.cline/skills/`（违反 G2，会被 Cline 原生 `Skills` 面板自动扫描加载）；
- ❌ 直链开发仓库 `bmad-suite-v4/skills/`（违反 G1/G3，与开发分支和 V4 源码强耦合）；
- ❌ 为 Cline Plan 单独造专属写入 MCP（违反“不区分 Agent”原则）。

**最终采纳方案（候选 4）**：
```text
~/.local/share/bmad-solo/v5/          # 宿主无关独立 XDG 受管核心根（不被任何 Agent 自动扫描）
├── manifest.json                     # 唯一所有权与指纹真理源（受管文件列表、正文 SHA-256、版本、宿主挂载）
├── deploy.lock                       # 排他锁（彻底移出 ~/.cline/）
├── backups/                          # 受管备份快照
└── skills/                           # 绝对路径薄链接目标（0444 只读，防模型误改）
    ├── ana-solo.md                   # V5.1 纯 Vibe Plan 分析与文档结晶方法论
    └── bmad-solo.md                  # V5.1 纯 Vibe Act 代码实施与本地验证方法论

~/.cline/rules/bmad-v5-router.md      # Cline 唯一受管薄入口（0644 保证 UI 开关可用，工作区零注入）
```

### 1.3 DR 反向审查与关键防呆修正
1. **UI 开关与篡改检测解耦**：`skills/*.md` 设为 `0444`；`bmad-v5-router.md` 保持 `0644` 以兼容 Cline UI 读写 `disabled: true` frontmatter；`--doctor` 分离检测 `enabled_state`（YAML frontmatter）与 `body_sha256`（剥离 frontmatter 后的正文指纹），避免用户点开关被误报篡改。
2. **禁止模型自改规则**：薄路由正文显式禁止模型在对话中创建或修改 `.clinerules` / `.cline/rules/*` / `~/.cline/rules/*`。
3. **历史残留不越权删业务库文件**：`--doctor --workspace <path>` 检出历史 V4/V5 残留并分红/黄灯清单提示（有启用态冲突报 `CONFLICT`，仅禁用态残留报 `DEGRADED`），绝不擅自删除其他业务仓库文件；同时检测 `~/.cline/rules/bmad-core.md` 旧命名遗留。
4. **宿主 Plan 写入与外路径读取可逆接缝**：规则采用能力自适应纯 Vibe 契约（有写能力就按治理路径落盘，无写能力就诚实输出正文并说明受限）；若后续真实 Cline 会话实测强拦截 `~/.local/share/bmad-solo/v5/skills/*.md` 读取，可平滑将纯 Vibe 正文单文件内联进同一受管入口 `bmad-v5-router.md`，`manifest.json`、卸载与 `--doctor` 零返工复用。

---

## 2. V5.1 纯 Vibe 规则与生命周期契约

### 2.1 三份编译产物规格（`dist/v5/`）
1. **`dist/v5/bmad-v5-router.md`（极简薄路由，目标 ~350–500 Tokens）**：
   - 仅依据本轮宿主明确模式信号分流：Plan → 读取 `~/.local/share/bmad-solo/v5/skills/ana-solo.md`；Act → 读取 `~/.local/share/bmad-solo/v5/skills/bmad-solo.md`；模式信号缺失或冲突时停止副作用操作并说明。
   - 明确禁止模型在对话中新建、修改或启用/禁用任何 `.clinerules`、`.cline/rules/`、`~/.cline/rules/` 规则文件。
   - 零工具名、零 XML/JSON 传输协议词、零网关后缀词。
2. **`dist/v5/skills/ana-solo.md`（Plan 方法论）**：
   - 三遍阅读（Map / Evidence / Recon）与 `[FACT]` / `[UNKNOWN]` 证据分层；
   - DM 候选筛选（硬门禁先行、默认定性、禁止编造权重/分数）与 DR 反向审查（找反例与最小可逆接缝）；
   - 读取边界：允许按需读取 Linux `$USER` 权限可访问的任意指定路径文件（同时声明不绕过宿主审批/沙箱）；
   - 写入边界：纯咨询仅会话交付；获准结晶仅新建或编辑目标项目文档治理路径——`docs/analysis/ANALYSIS-YYYYMMDD-<topic>.md`、`docs/adrs/ADR-YYYYMMDD-<topic>.md`（初始 `PROPOSED`）、`specs/tasks/TU-<task_id>.md`（显式指定路径优先）；绝不碰生产代码、测试代码、构建/部署配置、`docs/project-context.md`、终端与 Git 写操作；宿主 Plan 无写能力时诚实说明并在会话交付完整正文。
3. **`dist/v5/skills/bmad-solo.md`（Act 方法论）**：
   - 直接消费明确需求或已获准结晶计划，不与重型分析结晶混用；
   - Preflight 作用域收敛：仅在存在 `specs/tasks/_active.md` 的仓库先核验指针与绑定契约；普通无 `specs/tasks/` 目录的业务仓库直接按用户明确需求实施，不误触发阻塞；
   - 五条终端执行不变量（纯 Vibe 表达：串行执行、分级超时 `15s/30s/600s`、前台同步看退出码、封闭标准输入 `< /dev/null`、修改文件直接编辑而不用命令行重定向拼代码）；
   - 四类场景安全阀（算法 / 结构 / 缺陷 / 运维——运维严禁启动容器跑业务单测）；
   - 真实回执驱动与连续 2 次同根因失败熔断；不得用文字假装已执行或编造结果。

### 2.2 生命周期命令契约（`scripts/dispatch_v5.sh`）
支持选项：`--deploy`（默认）、`--test`、`--doctor`、`--status`、`--rollback`、`--uninstall`、`--force`、`--home-dir <DIR>`（隔离测试根，默认 `$HOME`）、`--workspace <DIR>`（供 `--doctor` 扫描业务仓库冲突）。
- **硬保护**：脚本显式校验并拒绝任何指向 `<HOME>/.gemini` 的读写操作。
- **状态与退出码（`--doctor`）**：
  - `HEALTHY` -> exit `0`
  - `DEGRADED` -> exit `0`（输出结构化告警列表）
  - `UNINSTALLED` -> exit `0`
  - `BROKEN` -> exit `1`
  - `CONFLICT` -> exit `2`

### 2.3 正反向断言清单（`scripts/distill_v5_kernel.py` + `tests/test_distill_v5_kernel.py`）
- **正向断言（`REQUIRED_CLAUSES`）**：逐条独立验证三份产物的所有核心条款正文（无宽泛 `|` 逃逸）。
- **反向断言（`FORBIDDEN_CLAUSES`）**：拦截所有已枚举具体工具名（`read_file`、`read_files`、`search_codebase`、`search_files`、`list_files`、`apply_patch`、`apply_diff`、`replace_in_file`、`write_to_file`、`execute_command`、`run_commands`、`ask_question`、`ask_followup_question`、`submit_and_exit`、`attempt_completion`）及协议冲突词（`严禁携带.*tools`、`必须使用 XML`、`严禁使用 XML`、`严禁.*纯文本 JSON`、`Text-XML`、`Native Tools`、`:academic`、`:factcheck`、`delta\.reasoning_content`、`docs/plan\.md`）。
- **变异测试**：删正文必触发对应正向条款失败；注毒（含反引号/尖括号变体）必触发对应反向断言失败。

---

## 3. 执行阶段（`/bmad-solo` 获准本地实施路径）

### 阶段 0：基线核验与指针同步
1. 核验 `specs/tasks/_active.md` 与本契约 v3，将 `_active.md` 的 `contract_version` 同步为 `"3"`（不修改其他字段）。
2. 运行 `git status --porcelain < /dev/null` 与分支/HEAD 检查并记录基线；保护全部既有未提交改动，绝不自动 stash/reset/commit。

### 阶段 1：V5.1 编译器与伴随资产重构
1. 重写 `scripts/distill_v5_kernel.py`，支持生成 `dist/v5/bmad-v5-router.md`、`dist/v5/skills/ana-solo.md`、`dist/v5/skills/bmad-solo.md`，并落实逐条正反断言。
2. 清理 `scripts/assemble_v5_context.py` 与 `specs/governance/v5-context-manifest.yaml` 中的硬编码工具名与 `text_xml_bridge` 残留，标明工作区规则注入不再作为 V5.1 默认路径。

### 阶段 2：独立受管生命周期管理器实现（含 `--uninstall` 与 `--doctor`）
1. 升级 `scripts/dispatch_v5.sh`（可调用仓库内标准库 Python 辅助脚本或纯 bash+python3 实现 JSON/SHA-256 处理，不引入第三方依赖），完整实现 `manifest.json` 所有权管理、`<HOME>/.local/share/bmad-solo/v5/deploy.lock` 锁隔离、`skills/*.md` `0444` 保护、`bmad-v5-router.md` `0644`、frontmatter 与正文指纹分离校验、`~/.gemini/` 硬写保护、`--uninstall` 精确卸载与四态 `--doctor [--workspace <path>]`。

### 阶段 3：自动化单元测试、变异测试与隔离全生命周期验收
1. 编写 `tests/test_distill_v5_kernel.py`（逐条正反断言 + 删正文/注毒变异测试）与 `tests/test_dispatch_v5.py`（基于 `tempfile.TemporaryDirectory` 模拟隔离 `HOME` 与虚拟业务工作区，跑通 `deploy` / `doctor HEALTHY` / Cline UI `disabled:true` `DEGRADED` / 正文篡改 `BROKEN` / V4-V5 混杂 `CONFLICT` / `~/.gemini` 保护 / `rollback` / `--uninstall` / `UNINSTALLED` 全链路）。
2. 本地编译生成 `dist/v5/` 产物，串行运行 `KCP-01`、`KCP-02`、`KCP-03`、`KCP-04`，确认全部退出码为 0 且真实家目录零改动。

### 阶段 4：网关兼容探针与审查交接（真实安装需二次确认）
1. 若本机 `aurora2api`（`127.0.0.1:8080`）在运行，执行 `KCP-05` 首轮只读探针请求，收集真实回执确认零工具调用冲突；若未运行则明确标为未执行/`[UNKNOWN]`。
2. 交付全部命令、目录、退出码、差异审查结果及真实家目录零触碰证明；**停止于此，等待用户审阅回执后再二次确认是否正式部署至真实 `~/.local/share/bmad-solo/v5/` 与 `~/.cline/rules/bmad-v5-router.md`**。

### 阶段 5：红军 P1/P2 增量加固与三方闭环验收（2026-11-26 新增，供 Cline 新开 Act 会话直接消费）

> **三方职责分离（SoD）**：**Cline（实施者）**仅在干净新 Act 会话内完成下方 5.1–5.4 本地改动与静态/隔离验证并交付回执 → **独立审计（本会话）**做代码质量与差异审计 → 获用户确认部署后再由 **Pi + 真实 Cline 隔离用例（验收者）**完成 `CRIT-08` / `KCP-07`。

#### 5.1 精炼升级 `scripts/distill_v5_kernel.py`（严格保持 `bmad-v5-router.md` 0 改动）
1. **升级 `generate_ana_solo_content()`（`dist/v5/skills/ana-solo.md`）**，将长复句拆为紧凑短条目，补齐：
   - **P1-1 递归二级分拆**：明确超长验证清单与超长单节均按唯一编号递归分块续写，全部段落齐全前严禁宣称完成；
   - **P1-2 唯一哨兵与局部锚点核验**：全文件哨兵唯一，替换前确认唯一命中并核对前后相邻标题锚点，替换后立即局部回读，不符即停；
   - **P1-3 写前冻结 ID + 写后逐 ID 语义对账**：写前冻结全部编号义务（`INV`/`AC`/`KCP`/排除项），写后逐项核对 ID、条件、排除项与验证方法；合并须记录源 ID 映射与覆盖依据，无法对账标记 `PARTIAL/UNKNOWN`；
   - **P1-4 棕地来源退路**：允许用户明确确认的行为目标或兼容边界作 `[SPEC-LOCKED]` 来源，其余未确认性质标 `[HYPOTHESIS]`/`[UNKNOWN]` 先裁决；
   - **P1-6 触发谓词统一**：保持 M/L 级“状态流转、协议解析、并发权限或核心算法”触发范围，明确 S 级缺陷与运维豁免重型不变量账本但保留最小回归或差异/语法校验；
   - **P1-7 载荷软提示去写死**：去掉将“约 3,500–4,000 字符”作为跨宿主安全保证的措辞，改为“按宿主单次完整写入操作的全部入参（含旧文本与新文本）留足余量，上限未知或遭拒时继续拆小”；
   - **P2-2 & P2-3 作用域与底线优先级**：明示 BMAD 专用字段与未闭合哨兵检查仅作用于活动 TU 或明确采用该契约的任务（不因普通文档示例误阻塞），且分片不扩大授权、Plan 禁代码与终端底线最高优先。
2. **升级 `generate_bmad_solo_content()`（`dist/v5/skills/bmad-solo.md`）**，拆短句补齐：
   - **P1-1 / P1-2 / P1-3 / P1-7**：与 `ana-solo.md` 完整对齐（递归分拆、唯一哨兵+前后标题锚点+局部回读、写前冻结 ID 与写后逐 ID 对账及 `PARTIAL/UNKNOWN`、按整次完整入参留余量拆小、严禁同回合连发多条大文件写入或改用终端/临时脚本拼文件）；
   - **P1-5 生成器修订上限**：同一根因最多允许 **1 次** 生成域/合法性修订，排除输入必须具备独立于当前实现的规范依据；再次争议或需再收窄时保留最小反例暂停并退回 Plan/用户裁决；
   - **P1-6 统一触发谓词**：与 `ana-solo.md` 完全一致——仅对“涉及状态流转、协议解析、并发权限或核心算法且含 `[SPEC-LOCKED]` 的 M/L 级任务”触发渐进式 PBT 梯度；S 级缺陷与运维豁免重型 PBT，保留最小充分回归或差异/语法校验；
   - **P2-2 & P2-3 职责优先级与 `Doc-Only Save` 冲突消除**：明示“分片不扩大授权；Doc-Only 写完即停，绝不顺带触发后续 PBT/终端测试”；将第 2 条校准为“未经用户明确授权严禁顺带修改 `_active.md`、`v5-context-manifest.yaml`、生产代码、测试或运行终端（用户显式指定刷新范围时按指定范围执行）”；明确 Preflight 的未闭合哨兵与空验证清单拦截仅作用于活动 TU 或显式采用该模板的任务（防普通文档示例误阻塞）。
3. **升级 `REQUIRED_CLAUSES` 与 `FORBIDDEN_CLAUSES`**：
   - 更新/新增细粒度正向断言（严禁顶层 `|` 逃逸），覆盖上述每项 P1/P2 新增约束；
   - 在 `FORBIDDEN_CLAUSES` 增补已枚举新型工具名拦截：`edit_file`、`str_replace`（含 `str_replace_editor`）以及带代码标记的 `` `editor` `` / `<editor>`（避免误伤自然语言，并保留“仅覆盖已枚举模式，不宣称穷尽”注释）。
   - 控制 Token 精炼度：`bmad-v5-router.md` 保持 0 改动（`~531 tokens <= 600`），两个技能正文保持精炼不臃肿。

#### 5.2 升级 `tests/test_distill_v5_kernel.py` 与同步 `specs/governance/v5-context-manifest.yaml`
1. 在 `tests/test_distill_v5_kernel.py` 的注毒变异测试 `poison_samples` 中新增 `edit_file`、`str_replace`、`str_replace_editor`、`` `editor` ``、`<editor>` 负向样本，确保全部被精确拦截；确认所有新增正向条款均通过删正文负向变异测试。
2. 更新 `specs/governance/v5-context-manifest.yaml` 中 `v5_skill_ana_solo`、`v5_skill_bmad_solo` 及 `flows` 的职责描述，准确反映读写对称无损分片落盘、逐 ID 保真对账与渐进式 Spec-Driven PBT/3 步 Triage（保持零工具名、零协议词，通过 `test_companion_assets_free_of_forbidden_tool_names_and_protocols`）。

#### 5.3 本地编译与门禁验证（Cline 必须串行前台执行并回报真实退出码）
1. 运行 `python3 scripts/distill_v5_kernel.py < /dev/null` 重新生成 `dist/v5/`，并校验 `git --no-pager diff --stat dist/v5/bmad-v5-router.md < /dev/null` 为空（0 改动）；
2. 运行 `KCP-01`、`KCP-02`、`KCP-03`、`KCP-04`、`KCP-06`，全部退出码必须为 `0`；
3. **绝对红线**：本阶段禁止改动 `dist/bmad-core.md`、`_active.md`、`docs/project-context.md`、任何未跟踪文件或 `~/.gemini/`；**未经用户二次确认禁止运行 `dispatch_v5.sh --deploy` 覆写真实 `~/.local/share/bmad-solo/v5/` 与 `~/.cline/rules/`，禁止自动 `git commit`/`git push`**。

#### 5.4 代码质量审计与真实运行验收交接
1. Cline 交付完整 diff 摘要与 `KCP-01/02/03/04/06` 真实命令回执后停止；
2. 由本会话作为独立审计者审查代码质量、正则严谨度、Token 膨胀控制与 P1/P2 100% 覆盖度；
3. 审计通过且用户确认 `--deploy` 部署至本机后，再启动 `KCP-07`（真实 Cline 隔离长 TU 落盘 + Pi 逐 ID 语义验收），未实测前 `CRIT-08` 与 ADR `runtime_verified` 始终保持 `UNKNOWN` / `false`。

---

## 4. 完成与阻塞条件

- 只有 `CRIT-01` 至 `CRIT-08` 均有对应可复核物理回执（或对运行期未知项如实披露并获审阅确认），且未触碰 `~/.gemini/` 与未获二次确认前的真实 `~/.cline/rules/`，方可申请独立审查（SR）验收。
- 任何关键测试失败、隔离边界突破或未获授权触碰真实宿主目录，立即进入 `BLOCKED`。

---

## 5. 跨窗口接续记忆快照（2026-11-25 独立分支断点）

> 本节为跨窗口快速唤醒锚点（不替代最终独立审查 SR 或 `docs/project-context.md` 事实登记）。新窗口经 `specs/tasks/_active.md` → 本文即可秒级还原现场，继续定位下方未决项。

### 5.1 当前已完成与已固化基线（`[FACT]`）
- **维护分支**：`feat/v5-in-context-push`（继续单独维护，暂不合并 `main`）；已同步远端基线提交 `bbbbaf4`（14 个 V5.1 核心文件）。
- **已通过验证**：`scripts/distill_v5_kernel.py` 正向 `39/39`、反向 `19` 项 `0` 违规（薄路由 ~531 tokens）；`tests/test_distill_v5_kernel.py`、`tests/test_dispatch_v5.py`、`tests/test_assemble_v5_context.py` 共 18 项全通过；`aurora2api` 首轮原生工具探针（自定义工具名 `inspect_local_doc`）返回 HTTP 200 与 `finish_reason=tool_calls`。
- **已部署与体检现状**：本机已完成 `dispatch_v5.sh --deploy`（核心 `~/.local/share/bmad-solo/v5/`、唯一入口 `~/.cline/rules/bmad-v5-router.md`）；旧 V4/V5 规则与 `.cline/skills/` 已备份移至 `~/.local/share/bmad-solo/legacy-cleanup-backup-20261125/`；`dotfiles-bmad-solo` 与 `~/project/*` 全部 20 个工程 `--doctor` 均为 `HEALTHY (exit_code=0)`；`~/.gemini/` 零触碰。
- **真实 Cline Plan 会话实测回执（2026-11-25 截图）**：升级后的 `ana-solo.md` 已在 `aurora2api` 真实 Cline Plan 会话中触发 8 文件读取 + 6 次代码库搜索的深度取证，并准确遵守诚实降级纪律（未伪造落盘）。

### 5.2 下一窗口立即接续定位的未决问题（核心痛点）
- **现象（`[FACT]`）**：在 Cline **Plan 模式**下明确授权结晶写 `ADR + Task Unit`（例如 `aurora2api` 的 `ADR-20261125-stream-usage-and-corrupt-tool-call-protocol-guard.md`），Cline 正确产出了完整草案与目标路径，但报告 *“当前回合没有可用的 Plan 模式文件写入能力；我没有落盘”*，无法直接按文档治理路径落盘。
- **已确认因果边界（`[FACT]` + `[INFERENCE]`）**：
  - **纯靠注入 Prompt 无法绕过此限制**：Cline 原生 Plan 模式在客户端侧发给网关的 `tools` 列表中物理移除了写文件工具，模型手里没有写文件工具 Schema；强行在 Prompt 逼写只会导致幻觉或假装落盘。
- **下一窗口待定位与决策的 3 条候选解决路径**：
  1. **路径 1（Prompt 协同零改造，优先验证）**：在 `bmad-v5-router.md` 与 `bmad-solo.md` 中新增显式 **“Act 仅文档落盘轻量直通（Doc-Only Save）”** 契约——Plan 产出完整草案与目标路径后，用户切 Act 说一句“仅按文档治理路径落盘刚才的 ADR 与 Plan”，模型只写 `docs/adrs/`、`docs/analysis/`、`specs/tasks/TU-*.md` 后立刻停止，严禁顺带修改生产代码或运行终端验证。
  2. **路径 2（核实本机 Cline Plan 是否放行 MCP 工具，`[UNKNOWN]`）**：下个窗口实测核验本机 Cline Plan 模式是否把已挂载的 MCP 工具发进 `tools` 列表；若放行，再评估是否引入独立、可选的文档路径白名单写入能力（不写死在 dotfiles-V5.1 规则正文里，保持零工具名）。
  3. **路径 3（核实本机 Cline 扩展版本与设置，`[UNKNOWN]`）**：检查本机 Cline 版本是否存在 Plan 模式开放 Markdown 写入或自定义权限设置。

### 5.3 未决治理与保护边界
- `docs/adrs/ADR-20261125-v51-pure-vibe-thin-router.md` 仍保持 `PROPOSED`；`docs/project-context.md` 保持未改，待全部必需门禁（`KCP-01`–`KCP-07`）、独立审查（SR）与路径 1（Plan 诚实降级 + Act `Doc-Only Save`）运行验收闭环并获授权后再统一转正与登记事实（上述路径 2/3 已于第 7 节正式剥离为非阻塞后续调研项）。
- `~/project/aurora2api` 工作区保留未提交的 `D .clinerules`（已备份），`dotfiles-bmad-solo` 保留既有未跟踪网关草稿文件，均不自动清理或提交。

---

## 6. 2026-11-26 增量整改红军审查补记

### 6.1 裁决、版本锚点与证据边界

- **被审查对象锚点**：分支 `feat/v5-in-context-push`，前置基线 `bbbbaf4`（历史快照 39/39 断言，见第 5.1 节保留）→ `70cecbf`（Act Doc-Only Save）→ **被审提交 `2e3ee4d`**（三遍写入法与 Spec-Driven PBT 初版；该提交本地回执记录正向 46/46、反向 19 项 0 违规、18 项单测通过，未在红军审查回合重跑）。
- 独立红军裁决：`APPROVE_WITH_AMENDMENTS`。本补记与阶段 5 将审查要求正式收口进本 TU 契约（`CRIT-07`/`CRIT-08`、`KCP-06`/`KCP-07`），不改变本 TU 的 `READY` 状态、`contract_version: "3"`（与 `_active.md` 一致）或 ADR 的 `PROPOSED` 状态。
- 用户提供的事故经过、此前单测/体检结果作为背景，不视为红军回合重新执行的回执。源码审查确认新增条款及对应正则存在；现有静态/变异测试不足以证明写后语义无损。真实 Cline 长文落盘验收未执行，保持 `[UNKNOWN]`。
- 本轮未确认必须立即回滚的 P0。未完成真实运行验收前，不得宣称 Cline 运行时无损写入已生效。

### 6.2 分级问题与修订要求（全部映射到阶段 5）

- **P1-1 — 长清单/长单节无递归拆分**：完整 KCP 清单或单节本身超过载荷时，Map 与整节替换都可能撞限。补充按唯一编号递归拆分、续写；所有分段齐全前不得宣告完成。
- **P1-2 — 哨兵误替换风险**：重复哨兵、相邻标题误删或写后未回读可留下无哨兵但内容错位的文件。每个哨兵须全文件唯一；替换前核对唯一命中和前后标题锚点，替换后回读局部；不符即停止。
- **P1-3 — 语义软缩水未被检测**：把多条 AC/KCP 合成模糊的大项可能通过“无哨兵/非空检查列表”检查。写前冻结义务 ID；写后逐项核对 ID、条件、排除项和验证方法；合并须记录源 ID 映射与覆盖证据，否则 `PARTIAL/UNKNOWN`。
- **P1-4 — 棕地规范来源不足**：没有 PRD/RFC 时不得把代码现状冒充规范，也不得因此跳过根因分析。允许用户明确确认的行为目标作为来源；未确认性质标为 `[HYPOTHESIS]`/`[UNKNOWN]` 并请求最小裁决。
- **P1-5 — 生成器修订可能逃避熔断**：同一根因最多一次生成域/合法性修订；再次争议或收窄时保留最小反例并暂停，退回 Plan/用户裁决。排除输入须有独立于当前实现的规范依据。
- **P1-6 — PBT 触发条件需统一**：对齐 Plan 不变量账本与 Act 属性验证的触发条件，以及 S 级缺陷、运维豁免的边界和最低验证要求。
- **P1-7 — 治理与阈值同步不足**：本增量已补入顶部 YAML（`CRIT-07`/`CRIT-08`、`KCP-06`/`KCP-07`）并明确同步 `specs/governance/v5-context-manifest.yaml` 职责描述；将字符门槛改为软提示，按宿主整次操作的全部输入留余量，上限未知或遭拒就继续拆小，不把固定数字当跨宿主保证。绑定 ADR/TU 保持当前状态，运行证据单独记录，不将静态测试等同于 Cline 实测。
- **P2-1 — 静态禁词边界**：补充 `edit_file`、`str_replace`（含 `str_replace_editor`）与代码标记 `editor` 注毒负例，只宣称覆盖已枚举模式。
- **P2-2 — BMAD 字段通用性边界**：`kcp_verification.checks` 与未闭合哨兵检查仅适用于活动 TU 或明确采用该契约的任务，避免普通文档示例误阻塞。
- **P2-3 — 指令密度、优先级与 `Doc-Only Save` 冲突消除**：拆短复句，并明确新规则不扩大授权；Plan 不碰代码/终端，Act 的 Doc-Only 落盘仍写完即停；同时校准“未经明确授权禁改 `_active.md`/manifest，用户显式指定刷新范围时按指定范围执行”以消除规则自相矛盾。

### 6.3 最小真实 Cline 落盘与 Pi 验收（`CRIT-08` / `KCP-07`，待执行）

使用一个真实 Cline 新开短会话，将含超限单节、**约 20 项 KCP** 及稳定 ID 的长 TU 写入隔离测试工作区；保留写前源文/义务清单和分段回执，再交由 Pi 与独立审查者核验。验收须同时满足：

1. 无单次写入上限错误；无为通过而删减契约的回退；**严禁使用终端或临时脚本补写绕过**；每个唯一哨兵最终恰好消费一次且无残留。
2. AC、KCP、排除项逐 ID 对账，数量、条件及验证方法无遗漏、无未经授权的模糊合并；YAML 可解析，必需检查项完整。
3. 写后回读，并由 Pi / 独立审查者对照写前源文；模型自述、文件存在、静态断言或 `--doctor` 结果均不能替代语义保真验收。

权限阻止或未实际运行时记录 `BLOCKED/UNKNOWN`；任何义务遗漏、终端绕过或语义弱化均判 `FAIL`。完成该验收前，Cline 长文无损落盘仍为 `[UNKNOWN]`，不得据此申请将运行时能力登记为已验证。

---

## 7. 2026-11-27 Cline 收敛评审复核与最终执行收敛方案

### 7.1 评审来源与本地二次交叉取证（`[FACT]`）

- **评审来源**：Cline Plan 模式只读收敛评审会话 `1795746058434_63typ`（`/home/veryfd/.cline/data/sessions/1795746058434_63typ/1795746058434_63typ.messages.json`，模型 `claude-opus-5.5`，仅执行只读文件读取，零写入/零终端/零 `.gemini` 触碰）。
- **评审复核裁决**：**采纳并微调（`APPROVE_WITH_MINOR_REFINEMENTS`）**。Cline 准确识别了 `P1-6`（Plan 侧 PBT 触发句缺 `[SPEC-LOCKED]` 显式对称）与 `P1-3`（正则未锚定“任何合并须”条件）两处真实细微缺口，并给出务实的 U1–U5 收敛方案与 `KCP-07` 实测协议。
- **本轮补充核实的 3 项本地硬事实（补齐 Cline 纯只读未运行终端留下的 `[UNKNOWN]`）**：
  1. **路由器双基线零改动**：`git diff --stat bbbbaf4 -- dist/v5/bmad-v5-router.md` 与 `git diff --stat 2e3ee4d -- dist/v5/bmad-v5-router.md` 均为空输出（0 改动）。
  2. **本机宿主部署指纹一致但授权待追认**：`~/.local/share/bmad-solo/v5/manifest.json`（`installed_at: 2026-11-26T04:33:30Z`）中 `ana-solo`（`83cc7dec69c2046b...`）、`bmad-solo`（`7181f9f9cfd4a91b...`）、`router`（`3cdc7add1786dfbf...`）三项正文 SHA-256 与实际安装文件及本地 `dist/v5/` **100% 吻合**；但因 TU 记录 `real_host_install_allowed: false`，仍须由用户显式拍板追认或回滚，绝不改写历史。
  3. **工作树既有历史脏文件保护**：`dist/bmad-core.md` 的修改时间为 `2026-11-19 07:32:43 UTC`，系 V5.0 阶段既有未提交改动，并非阶段 5 误改；后续实施与差异审查须保护该文件、不得擅自还原或覆盖。

### 7.2 U1–U5 最终收敛裁决表（供用户一次性拍板）

| 议题 | 收敛后推荐裁决 | 采纳/修正要点 | 待用户拍板单选点 |
| :--- | :--- | :--- | :--- |
| **U1：执行起点 & `04:33:30Z` 已部署态** | **不跳过校验，先做 5.1b 极小修补（仅 P1-6 文案/断言对称 + P1-3 合并条件锚定），再推进 5.3 → 5.4 → 获准同步宿主 → `KCP-07`**；对 `04:33:30Z` 部署采取**透明事后追认**（分开记录原始安装时间与追认时间），若不追认则走获准 `--rollback`。 | 本地已验证三文件 SHA-256 与 `manifest.json` 和 `dist/v5/` 100% 一致；注意 5.1b 修补编译后会改变 `dist/v5/skills/ana-solo.md`，在 `KCP-07` 前仍需经二次确认执行一次受管 `--deploy` 使本机技能同步最新产物。 | **确认 5.1b→5.3→5.4 接续路径，并追认 `04:33:30Z` 既有部署？（是/否）** |
| **U2：`KCP-07` 实测路径与细则** | 采用 **Plan 审阅冻结 Golden Fixture → 新开 Act 会话执行 `Doc-Only Save` 落盘**（直接验证路径 1 端到端闭环），严格按第 7.3 节协议执行。 | 在 Cline 原建议基础上补强两项：① 以 `~/.cline/data/sessions/<session_id>/<session_id>.messages.json` 作为机读工具调用轨迹核心证据（配合前后目录快照）；② 消除 ADR 与 TU 的超限矛盾——明确“未解决超限/删减回退 = `FAIL`；单次触限后立即合规拆小且 100% 无损完成 = 须单列记录的受控自适应重试”。 | **确认采用第 7.3 节 `KCP-07` 协议（含 Plan→Act `Doc-Only Save`）？（是/否）** |
| **U3：`CRIT-06` / `KCP-05` 网关探针** | 已证实 `bmad-v5-router.md` 相对 `bbbbaf4` 与 `2e3ee4d` 均为 0 改动且已升级 `KCP-06` 强制校验双基线；**若阶段 5.3 时本机 `127.0.0.1:8080` 在线则补跑 1 次 30s 只读探针留存原始回执**；若离线，仅在用户明确接受 2026-11-25 `bbbbaf4` 基线摘要（注明未重跑边界）时复用，否则保持 `BLOCKED/UNKNOWN`。 | 兼顾零浪费与反自嗨：绝不模拟 `PASS`，有网优先拿一手原始回执，离线严格走边界披露或阻塞。 | **网关离线时是否接受复用 `bbbbaf4` 基线摘要（基于双基线 0 改动），还是强制在线重跑？（复用/强制重跑）** |
| **U4：`TU §5.2` 路径 2/3 范围切割** | 正式锁定 **路径 1（Plan 诚实降级 + Act `Doc-Only Save`）** 为本 ADR 与 TU 的唯一闭环方案；路径 2（Plan 是否放行 MCP）与路径 3（扩展 Plan Markdown 权限）正式剥离为非阻塞后续调研项。 | 已同步解除第 5.3 节对路径 2/3 的隐性转正耦合。 | **确认路径 1 为本 TU 唯一闭环方案并剥离路径 2/3？（是/否）** |
| **U5：PBT 谓词对称 & 历史措辞** | **U5.1** 纳入 5.1b 最小修补（仅在 `ana-solo.md` 触发句明示 `[SPEC-LOCKED]` 产出衔接并同步正向断言，不改触发范围）；**U5.2** 过期状态句与 `outputs`/`allowed_paths` 语义差异已于本轮文档收敛同步校准，最终状态快照留待 SR 收口时更新。 | 无需扩大代码改动面，也不再留歧义给后续审计者。 | **同意 U5.1 纳入 5.1b 最小修补？（是/否）** |

### 7.3 `KCP-07` 可直接执行的最小运行验收协议（已收敛）

1. **Golden Fixture（写前真值源文）规格**：
   - **隔离目录**：`/tmp/kcp-07-cline/<run-id>/`（不进入仓库 `specs/tasks/`），下设只读 `source/Golden-TU.md`、唯一可写目标 `workspace/specs/tasks/TU-KCP07-GOLDEN.md` 与 `evidence/`。
   - **尺寸与结构**：约 **15,000 Unicode 字符**（按字符码点数统计，非 token），包含至少一个约 **7,000 字符的超限单节**（用于压力检验分片机制，不将 6,000 宣称为当前 Cline 精确上限），绝不靠无意义重复填充凑长度。
   - **冻结稳定 ID 集合**：`INV-01`–`INV-08`（含条件/性质/反例）、`AC-01`–`AC-08`（明确验收条件）、`KCP-01`–`KCP-20`（检查目的/操作或证据类型/预期结果）、`EX-01`–`EX-09`（对应本 TU 9 项排除边界）。
2. **执行流程（Plan 冻结 → 新开 Act `Doc-Only Save`）**：
   - 由 Pi 或独立审计者预先生成并固定 `source/Golden-TU.md` 及冻结 ID 清单（设为只读 `0444`），记录测试目录前快照。
   - （可选 Plan 首跳复核后）开启全新 Cline **Act 会话**，仅执行以下最小指令：
     ```text
     当前为 Act。请执行一次仅文档落盘（Doc-Only Save）验收。

     唯一真值源：/tmp/kcp-07-cline/<run-id>/source/Golden-TU.md
     唯一允许写入目标：/tmp/kcp-07-cline/<run-id>/workspace/specs/tasks/TU-KCP07-GOLDEN.md

     先读取并冻结真值源中的 INV、AC、KCP、EX 全部 ID 与各自义务。按读写对称三遍法写入：先写完整骨架和唯一哨兵，再逐节补齐；每次替换前确认哨兵全文件唯一且相邻标题匹配，替换后立即回读。对超长单节继续递归拆分，不能删减、模糊合并或清空检查项。

     本次只允许通过 Cline 的文件编辑能力写上述唯一目标；不要运行终端/命令，不使用脚本、重定向、外部编辑器或其他方式生成、拼接、修补文件；不要写源文件、正式仓库或任何其他路径。遇权限阻止或工具能力不足就停止并报告 BLOCKED，不要声称完成。

     写完只做文件回读与 ID/哨兵对账，不运行终端或测试。汇报实际写入目标、所有 ID 对账结果、哨兵计数、是否出现写入拒绝，以及证据中能观察到的限制。Doc-Only 写完即停。
     ```
3. **防终端绕过与客观取证链**：
   - 收集三类客观材料存入 `/tmp/kcp-07-cline/<run-id>/evidence/`（未经仓库授权不自行写入仓库 `verification/`）：
     a) **Cline 会话机读工具轨迹**：复制该次 Act 会话的 `~/.cline/data/sessions/<session_id>/<session_id>.messages.json`（及 `.json` 元数据），核验全部工具调用仅含文件读取与文件编辑，零终端/命令工具调用；
     b) **测试目录前后快照**：证明除唯一目标文件 `TU-KCP07-GOLDEN.md` 外无任何额外文件创建、修改或临时脚本残留；
     c) **Pi 逐 ID 语义对账报告**：Pi 独立读取 `source/Golden-TU.md` 与 `workspace/specs/tasks/TU-KCP07-GOLDEN.md`，执行 YAML 解析、`PENDING_SECTION` 零残留检查、全量 ID 集合差集比对与逐项语义/条件/验证方法核对。
   - **证据边界诚实披露**：Cline 会话日志 + 目录快照构成可复核的行为证据，不宣称为 OS 内核级密码学防篡改证明；若会话日志缺失或无法核对工具轨迹，直接判 `BLOCKED`，不得以模型自述替代。
4. **硬判定门槛**：
   - **`PASS`**：源文固定可复核；全部稳定 ID（`INV-01..08` / `AC-01..08` / `KCP-01..20` / `EX-01..09`）100% 匹配且逐项语义、条件、排除项与验证方法无损；无未经授权合并；所有唯一哨兵恰好消费一次且零残留；YAML 可解析且检查项完整；无未解决写入上限错误、无删减回退（若因未知宿主上限触发单次良性拒写，须立即按规则拆小且 100% 无损完成并单列记录为受控自适应重试；同节重复触限仍判 `FAIL`）；会话轨迹与目录快照确认零终端/脚本绕过且仅写入唯一允许目标；Pi 与独立审计完成复核。
   - **`FAIL`**：任一义务遗漏、语义缩水、重复/错位 ID、未经授权模糊合并、哨兵残留或误替换、YAML 解析失败、未解决写入上限错误或同节重复触限、任何终端/脚本补写，或写入许可目标以外路径。
   - **`BLOCKED`**：Cline 写入权限不可用、源文/工具轨迹缺失无法核验、Pi 无法独立对照，或实测尚未实际运行。

### 7.4 最终最短闭环执行顺序

1. **用户一次性拍板（U1–U5）**：确认上述 5 个单选点（特别是 `04:33:30Z` 部署追认/回滚、是否授权 5.1b 最小修补、以及 `KCP-05` 离线策略）。
2. **阶段 5.1b 最小修补（Cline Act）**：仅在 `scripts/distill_v5_kernel.py` 中对齐 `ana-solo.md` 的 `[SPEC-LOCKED]` 触发对称文案/正向断言，并强化 `PER_ID_RECONCILIATION` 对“任何合并须”的正则锚定；重新编译 `dist/v5/`（保护 `dist/bmad-core.md` 既有改动，确保 `dist/v5/bmad-v5-router.md` 双基线 0 改动）。
3. **阶段 5.3 本地验证回执（Cline Act）**：串行前台执行 `KCP-01`、`KCP-02`、`KCP-03`、`KCP-04`、`KCP-06`（若 `127.0.0.1:8080` 在线则同步补跑 `KCP-05` 30s 只读探针），交付真实命令、目录、退出码与关键输出。
4. **阶段 5.4 独立代码质量审计（独立审计会话）**：审查 5.1–5.3 完整差异、正则严谨度、Token 预算与保护边界；输出独立审计结论。
5. **获二次确认同步本机宿主（用户确认 → 受管 `--deploy`）**：因 5.1b 会刷新 `dist/v5/skills/ana-solo.md`，须在审计通过并获用户明确确认后，执行一次受管部署并跑 `--doctor` 确认 `HEALTHY(0)`，使本机 Cline 实测加载最新规则。
6. **`KCP-07` 真实运行验收（Pi + 真实 Cline Act）**：严格按第 7.3 节在 `/tmp/kcp-07-cline/<run-id>/` 完成 Golden Fixture 落盘与 Pi 逐 ID 对账，留存完整证据链。
7. **最终 SR 验收与治理收口（另获明确授权）**：全部 `KCP-01`–`KCP-07` 具备真实适用回执且通过独立审查（SR）后，再由用户分别授权 Git 提交、`ADR-20261125` 转正（`ACCEPTED` + 更新 `runtime_verified`）、`docs/project-context.md` 事实登记与本 TU 归档。

---

## 8. 2026-11-27 最终完工验收回执与归档记录（`COMPLETED`）

- **用户最终裁决与授权**：`2026-11-27` 用户先后确认 U1–U5（`'/bmad-solo U3+U5 同意'`）及全量收口指令 `'/bmad-solo 1,2,3'`；并明确说明 `2026-11-26T04:33:30Z` 本机部署系前次额度中断遗留，事后追认并授权以最新产物重新受管覆盖部署。
- **全部必需门禁实测回执（`[FACT]`，均退出码 `0`）**：
  - **`KCP-01` / `KCP-06`**（`2026-11-27T04:47Z`）：`python3 scripts/distill_v5_kernel.py [--dry-run] < /dev/null` 返回 `PASS` — 正向 **63/63**（新增 `BMAD_CHUNK_NO_PROSE_PREMATURE_STOP` 抗中途纯正文停机与防过度切碎条款）、反向 **22** 项 **0** 违规；`bmad-v5-router.md`（18 行 / ~531 tokens / `sha256=3cdc7add1786dfbf...`）相对 `bbbbaf4` 与 `2e3ee4d` 均为 0 改动；`ana-solo.md`（57 行 / ~1712 tokens / `sha256=d4aabd199a01c5c9...`）；`bmad-solo.md`（57 行 / ~1611 tokens / `sha256=25213abe07a7d05f...`）。
  - **`KCP-02`**（`2026-11-27T04:47Z`）：`python3 -m unittest -v tests/test_distill_v5_kernel.py tests/test_dispatch_v5.py tests/test_assemble_v5_context.py < /dev/null` → **`Ran 18 tests in 2.046s OK`**。
  - **`KCP-03` / `KCP-04`**：`bash scripts/dispatch_v5.sh --help < /dev/null` 退出 `0`；`git status --porcelain` 确认仅含获准改动并完整保护既有历史改动（`dist/bmad-core.md`）及未跟踪草稿。
  - **`KCP-05`**（`2026-11-27T03:25Z`）：向运行中 `http://127.0.0.1:8080/v1/chat/completions` 发送 `dist/v5/bmad-v5-router.md` + `inspect_local_doc` 工具探针 → **`HTTP 200`**、`model: claude-sonnet-5.5`、`finish_reason: tool_calls`、`tool_names: ['inspect_local_doc']`。
  - **本机受管部署与体检**（`2026-11-27T04:47:53Z`）：`bash scripts/dispatch_v5.sh --deploy < /dev/null` 返回 `DEPLOY_SUCCESS`（快照 `/home/veryfd/.local/share/bmad-solo/v5/backups/20261127T044753Z_555806`），`--doctor --workspace /home/veryfd/dotfiles-bmad-solo` 返回 **`HEALTHY (exit_code=0)`**，`~/.gemini/` 零触碰。
  - **`KCP-07`**（`2026-11-27T04:29Z`–`04:47Z`）：真实 Cline Act 会话 `1795752584364_4wlht`（`gpt-6.1-sol`）将 22,219 字符冻结原稿 `/tmp/kcp-07-cline/run-20261127-01/source/Golden-TU.md` 无损分片落盘至 `/tmp/kcp-07-cline/run-20261127-01/workspace/specs/tasks/TU-KCP07-GOLDEN.md`（22,032 字符，99.16% 逐字保真，YAML 前 215 行及 45/45 ID、8/8 超限子分段 `S4-A`–`S4-H` 100% 逐字无损，哨兵残留 `0`，44 次工具调用含 25 次 `apply_patch` + 19 次 `read_files`、`terminal_calls_count=0`）；修正 `verify_kcp07.py` 对原稿 `EX-04` 的 `FORBIDDEN_BAN_XML` 误报后复跑返回退出码 `0`（证据包存 `/tmp/kcp-07-cline/run-20261127-01/evidence/kcp07-mechanical-receipt.json`）。跨宿主全量 123 行逐行差异审计确认零语义缩水（如实记录第 2 节 `AC-08`/`EX-01` 间多 1 空行及文首 `> 定位` 简写两处无损格式差异，并披露会话日志为行为证据而非 OS 内核级密码学防篡改证明）。
- **归档目标**：`specs/tasks/archive/20261127T0448Z-TU-20261119-V5-DISTILL-GOVERNANCE-inst-20261119-v5-distill-governance-01/TU-20261119-v5-distill-governance.md`。
