---
adr_id: "ADR-20261125-V51-PURE-VIBE-THIN-ROUTER"
status: ACCEPTED
date: "2026-11-25"
accepted_on: "2026-11-27"
owner: "项目维护者"
supersedes: "ADR-20261116-BMAD-V5-IN-CONTEXT-PUSH"
supersedes_scope: "在设计上替代 ADR-20261116 中已过时的‘客户端严禁携带 tools 字段 / text_xml_bridge’、‘向业务仓库注入 .cline/rules/active-context.md’、‘清单中枚举具体工具名’及‘锁文件置于 ~/.cline/’条款；不追改 ADR-20261116 历史 ACCEPTED 记录"
task_file: "specs/tasks/archive/20261127T0448Z-TU-20261119-V5-DISTILL-GOVERNANCE-inst-20261119-v5-distill-governance-01/TU-20261119-v5-distill-governance.md"
analysis_file: "docs/analysis/ANALYSIS-20261119-aurora2api-tool-loop-compiler.md"
scenario: structural
impact_tier: M
runtime_verified: "verified (gateway: aurora2api HTTP 200 finish_reason=tool_calls on bmad-v5-router.md; host: Cline Act gpt-6.1-sol session 1795752584364_4wlht 22,032-char lossless chunked write KCP-07 PASS with 99.16% verbatim fidelity, 45/45 IDs + 8/8 S4 subsections, 0 sentinels, 0 terminal calls; local XDG deploy HEALTHY)"
session_id: "a6bb27ea-dd64-4ebc-91e5-2492664026a4"
authorization: "2026-11-27 用户指令：'/bmad-solo 1,2,3'（批准完成抗中途停机加固、全量 KCP-01..07 实测收口、本机受管部署、ADR 转正、事实基线登记、TU 归档与定向 Git 提交）"
---

# ADR-20261125：BMAD-Solo V5.1 纯 Vibe 薄路由、零工具协议干预与独立受管生命周期

- **状态**：`ACCEPTED`（2026-11-27 全部必需门禁 `KCP-01`–`KCP-07` 通过、跨宿主独立审计完成并获用户 `/bmad-solo 1,2,3` 正式转正）
- **日期**：2026-11-25（2026-11-27 转正）
- **决策所有者**：项目维护者
- **关联任务契约（已归档）**：[TU-20261119-v5-distill-governance.md](../../specs/tasks/archive/20261127T0448Z-TU-20261119-V5-DISTILL-GOVERNANCE-inst-20261119-v5-distill-governance-01/TU-20261119-v5-distill-governance.md)
- **前置分析依据**：[ANALYSIS-20261119-aurora2api-tool-loop-compiler.md](../analysis/ANALYSIS-20261119-aurora2api-tool-loop-compiler.md) 及 2026-11-25 跨仓库只读取证与 DM/DR 裁决
- **替代关系**：仅在设计上替代 [ADR-20261116-bmad-v5-in-context-push-architecture.md](ADR-20261116-bmad-v5-in-context-push-architecture.md) 的旧通信协议、工具名枚举与工作区规则注入条款；不修改历史记录，不涉及 [ADR-20261028](ADR-20261028-adaptive-backpressure-and-lossless-distillation.md) 的自适应背压原则。

---

## 1. 背景与一手取证事实 (`[FACT]`)

1. **V5.0 规则与 `aurora2api` 线上工具协议正面冲突**：
   - 70% API 网关侧（`/home/veryfd/project/aurora2api`）已完成 `TU-20261119` 协议编译器闭环并演进至 `ADR-20261123` 严格定界流式透传（`internal/api/chat.go:854-886, 1192-1195, 2349-2353` 与 `internal/upstream/studioglobal/payload.go:172-190`）：上游 Web 模型必须通过 `<tool_call>{"name":"...","arguments":{...}}</tool_call>` 发起调用，且网关取消自主纠偏重发（无合法 `<tool_call>` 直接返回 `finish_reason: "stop"`）。
   - 旧版 V5.0（`dist/bmad-core.md`）中“严禁使用 XML 标签包装工具”“严禁在普通正文中输出 XML 标签或纯文本 JSON”及硬编码工具名（`<read_file>`、`ask_question`、`submit_and_exit`）与网关指令直接矛盾，易压制上游模型输出导致工具幻觉或停机。
2. **多版本混杂与 Cline 自动发现污染**：
   - 现场取证核实 `~/project/aurora2api` 曾同时并存 5 份 V4/V5 规则文件（全局 `bmad-core.md` + 工作区 `active-context.md`、`bmad-core.md`、`bmad-router.md`、`.clinerules`）以及两套自动扫描的 `.cline/skills/{ana-solo,bmad-solo}` 旧 V4 技能包。
   - 旧 `scripts/dispatch_v5.sh` 缺乏 `--uninstall` 精确卸载与明确健康度判定，且在 `~/.cline/` 下创建 `.bmad_dispatch.lock`。
3. **宿主隔离与通用性硬约束**：
   - Antigravity-Gemini 原生模型下 V4（`~/.gemini/config/plugins/bmad-suite/`）运行顺畅，V5 试点期间必须 100% 物理隔离 `~/.gemini/`；
   - dotfiles-V5.1 方法论核心必须保持**宿主无关（不区分 Agent）**，仅在部署适配层优先服务 Cline，待稳定后再扩展至其他宿主。

---

## 2. 架构决策

### 决策一：三层彻底解耦与“纯 Vibe 零工具名”铁律
- **API 网关层（`aurora2api`）**：独占 `<tool_call>` 协议编译、定界解析与流式生命周期；
- **客户端 Agent 与上游 Model**：直接基于实时声明的 Tool Schema 自主协商工具与 MCP 工具选择（dotfiles 不做工具/MCP 路由优选，不附工具调用示例）；
- **dotfiles-V5.1 方法论层**：全部采用自然语言意图（Vibe 语言），**零具体工具名、零 XML/JSON 传输编码禁令、零网关后缀耦合**，只定义模式职责、读写路径边界、证据纪律与背压熔断。

### 决策二：Plan / Act 绝对路径薄链接强分离与读写路径边界
- 全局常驻资产压缩为极简薄路由（`~535 tokens`），不同时常驻两套完整长规则：
  - **Plan 模式 → 按需冷加载 `ana-solo.md`**：负责三遍阅读、证据分层、DM/DR 与获准文档结晶；允许读取当前 Linux `$USER` 权限可访问的任意指定路径（不绕过客户端审批）；纯咨询仅会话交付；获准结晶仅写入目标项目文档治理路径（`docs/analysis/ANALYSIS-YYYYMMDD-<topic>.md`、`docs/adrs/ADR-YYYYMMDD-<topic>.md` 初始 `PROPOSED`、`specs/tasks/TU-<task_id>.md`，显式路径优先），绝不触碰生产代码、测试代码、构建配置、`docs/project-context.md`、终端与 Git 写操作；若当前宿主 Plan 模式无写能力则诚实降级为会话输出正文。
  - **Act 模式 → 按需冷加载 `bmad-solo.md`**：专职消费明确需求或已获准计划，实施代码修改与本地验证，不与文档结晶混在同一模式；Preflight 指针检查仅对存在 `specs/tasks/_active.md` 的仓库生效，普通业务仓库不误阻塞；遵守五条终端执行不变量、四类场景安全阀、真实回执与连续 2 次同根因熔断。
- 规则正文显式禁止模型在对话中新建、修改、删除或切换 `.clinerules`、`.cline/rules/`、`~/.cline/rules/` 及 `~/.local/share/bmad-solo/` 下的规则文件。

### 决策三：独立 XDG 受管核心、Cline 单一薄入口与零工作区注入
采用独立于任何 Agent 自动扫描目录的 XDG 受管安装根：
```text
~/.local/share/bmad-solo/v5/          # 非任何 Agent 自动发现目录
├── manifest.json                     # 唯一所有权与正文 SHA-256 指纹真理源 (0600)
├── deploy.lock                       # 排他锁（移出 ~/.cline/）
├── backups/                          # 受管备份快照
└── skills/                           # 绝对路径薄链接目标 (0444 只读)
    ├── ana-solo.md
    └── bmad-solo.md

~/.cline/rules/bmad-v5-router.md      # Cline 唯一受管薄入口 (0644 兼容 UI 开关)
```
- **零工作区规则注入**：V5.1 默认绝不向任何业务仓库写入 `.cline/rules/active-context.md` 或 `.cline/rules/bmad-core.md`，从根源消除跨项目多版本混杂。
- **物理冻结 `~/.gemini/`**：部署、体检与卸载逻辑硬编码拒绝读写任何包含 `.gemini` 的路径。

### 决策四：`manifest.json` 精确卸载与明确健康度判定
- **`--uninstall`**：严格基于 `manifest.json` 校验正文 SHA-256 后精确移除受管资产与空目录；用户手工修改过的文件拒绝静默删除（除非显式 `--force`）；零触碰第三方规则、业务仓库文件与 `~/.gemini/`。
- **`--doctor [--workspace <path>]`**：输出确定裁决及退出码——`HEALTHY (0)`、`DEGRADED (0)`、`UNINSTALLED (0)`、`BROKEN (1)`、`CONFLICT (2)`；将 Cline UI 的 `disabled: true` YAML frontmatter 开关与规则正文 SHA-256 分离校验，避免切换 UI 开关误报篡改；同时扫描全局与目标工作区的 `.clinerules`、`.cline/rules/`、`.cline/skills/` 冲突与 `~/.gemini/` 泄露。

### 决策五（2026-11-26 增补）：读写对称无损分片落盘与 Spec-Driven PBT 极简协议
为应对客户端单次编辑入参上限（如 Cline `editor` 6,000 字符入参墙诱发删减契约）及大载荷同轮连发漏闭合标签风险，同时在暂不引入 DST 的前提下提前吸收 Spec-Driven PBT 核心机制，在保持 `bmad-v5-router.md` 零改动（$\le 600$ tokens）及纯 Vibe 零工具名红线的前提下，仅在冷加载技能 `ana-solo.md` 与 `bmad-solo.md` 中增量植入以下协议（已吸纳 2026-11-26 独立红军 P1/P2 全部修订）：
1. **读写对称递归分片与哨兵锚定**：中小文档单文件一次写完；超长文档或遇单次写入长度拒绝时，按宿主单次完整写入操作的全部入参（含旧文本与新文本）留足余量分块，严禁把固定字符数作为跨宿主安全保证，上限未知或遭拒时继续拆小。超长验证清单与超长单节均支持按唯一编号递归二级拆分；全文件哨兵必须唯一，替换前确认唯一命中并核对前后相邻标题锚点，替换后立即局部回读，不符即停；严禁同回合连发多条大文件写入，严禁改用终端重定向或临时脚本拼文件。
2. **写前冻结编号义务 + 写后逐 ID 语义对账**：写前登记全部编号义务（`INV`/`AC`/`KCP`/排除项），写后逐项核对 ID、条件、排除项与验证方法；任何合并须列出源 ID 映射与覆盖依据，无法对账标记 `PARTIAL/UNKNOWN`，严禁通过删减不变量、模糊合并或清空验证清单凑长度。
3. **统一触发谓词的 Spec-Driven PBT 与 3 步 Triage 上限**：Plan 与 Act 统一仅对“涉及状态流转、协议解析、并发权限或核心算法且含 `[SPEC-LOCKED]` 的 M/L 级任务”启用逻辑内嵌不变量账本（不强建独立 `output/invariants.md`）与渐进式 PBT 梯度（确定性边界/全切分表驱动与有界状态序列 → 语言原生 fuzz → 项目已有库 → 显式获准且核验兼容的跨语言引擎，禁隐式装依赖）；S 级缺陷与运维豁免重型 PBT（仍保留最小充分回归或差异/语法检查）。棕地无正式 PRD/RFC 时允许用户明确确认的行为目标/兼容边界作为 `[SPEC-LOCKED]` 来源，其余未确认性质标 `[HYPOTHESIS]`/`[UNKNOWN]` 先裁决。PBT 失败按 ① 复现 → ② 合法输入域与独立规范依据（`Legitimacy`）→ ③ 真实影响（`Impact`）分诊；同一根因最多允许 **1 次** 生成域修订，再争议或再收窄立即暂停退回 Plan/用户裁决。
4. **职责优先级与作用域收敛**：显式声明“分片不扩大授权；Plan 禁代码/终端；Act 的 Doc-Only 写完即停；未经用户明确授权严禁顺带修改 `_active.md`、`v5-context-manifest.yaml` 或生产代码（用户显式指定刷新范围时按指定范围执行）”。`kcp_verification.checks` 与未闭合 `PENDING_SECTION` 拦截仅作用于活动 TU 或明确采用该契约的任务，避免普通仓库示例误阻塞。

---

## 3. 被否候选与 DM 理由

| 被否候选 | 否决依据（硬门禁 / DM 取舍） |
| :--- | :--- |
| 复用 `~/.gemini/config/plugins/bmad-suite/skills/` 作为薄链接源 | 违反 Gemini V4 物理隔离硬门禁（G3），V5 迭代或卸载风险波及 Antigravity-Gemini 生产环境。 |
| 将 V5 技能放入 `~/.cline/skills/` | 违反防自加载硬门禁（G2），会被 Cline `Skills` 面板自动扫描发现并触发 `use_skill` 冲突。 |
| 薄链接直接指向开发仓库 `bmad-suite-v4/skills/` | 违反独立卸载与版本稳定门禁（G1/G3），与开发分支及 V4 源码耦合，切分支即导致漂移。 |
| 为 Cline Plan 模式单独开发专属文档写入 MCP | 违反“dotfiles-V5.1 不区分 Agent”架构原则，且 Cline Plan 是否放行 MCP 属宿主私有能力边界。 |
| 在 dotfiles 内编写工具/MCP 优选指引与参数示例 | 违反零工具名与宿主无关约束，与客户端动态 Schema 漂移并挤占首轮上下文注意力。 |

---

## 4. 架构不变量与 DR 反向审查边界

### 核心不变量
1. **零工具名与零协议词不变量**：`dist/v5/` 全部生成资产及伴随 V5 配置须通过细粒度正反静态断言及删正文/注毒变异测试。
2. **宿主隔离不变量**：V5 生命周期工具在任何模式下绝不向 `~/.gemini/` 写入文件，也不自动向业务仓库注入工作区规则。
3. **单一真相源不变量**：受管所有权只由 `~/.local/share/bmad-solo/v5/manifest.json` 裁决，卸载与健康度不得靠猜测文件名推断。
4. **文档槽位分离不变量**：`_active.md` 只做活动焦点薄指针，Task Unit 绑定执行计划与 `adr_file`，ADR 保存架构裁决，`docs/project-context.md` 仅在整体验收通过并另获授权后登记稳定事实。

### DR 反例与最小可逆接缝
- **反例 1（Cline UI 开关修改 frontmatter）**：已通过 `bmad-v5-router.md` 保持 `0644` 与 frontmatter/正文哈希分离校验化解。
- **反例 2（特定客户端拦截工作区外绝对路径读取）**：若某宿主强拦截 `~/.local/share/bmad-solo/v5/skills/*.md` 读取，可平滑将纯 Vibe 正文单文件内联进同一受管入口 `bmad-v5-router.md`，`manifest.json`、卸载与 `--doctor` 无需重构。
- **反例 3（Cline 原生 Plan 模式无本地写能力）**：由 `ana-solo.md` 的能力自适应条款诚实降级为会话输出完整结晶正文，不伪造落盘，也不迫使 V5.1 绑定特定客户端补丁。

---

## 5. 转正条件与证据边界

- 本 ADR 已于 **2026-11-27** 正式转正为 **`ACCEPTED`**；全部必需验证门禁（`KCP-01`–`KCP-07`）真实命令与回执归档于绑定任务契约 [TU-20261119-v5-distill-governance.md](../../specs/tasks/archive/20261127T0448Z-TU-20261119-V5-DISTILL-GOVERNANCE-inst-20261119-v5-distill-governance-01/TU-20261119-v5-distill-governance.md)，稳定事实已同步登记于 [project-context.md](../project-context.md)。
- **实测补强沉淀**：`KCP-07` 真实 Cline 运行中发现“尚有未闭合哨兵时仅输出进度播报而不调工具会被宿主判为提前 `COMPLETED`”，已在 `bmad-solo.md` 中固化“禁中途纯正文停机与防过度切碎”条款并通过 63/63 正向、22 反向、18 项单测与 `HEALTHY(0)` 宿主重装复验。

## 6. 2026-11-26 增量整改独立红军审查

- **审查对象锚点**：分支 `feat/v5-in-context-push`，前置基线 `bbbbaf4`（历史快照 39/39 正向断言）→ `70cecbf`（Act Doc-Only Save）→ **被审提交 `2e3ee4d`**（三遍写入法与 Spec-Driven PBT 初版；该提交本地回执记录正向 46/46、反向 19 项 0 违规、18 项单测通过，未在红军回合重跑）。
- **裁决**：`APPROVE_WITH_AMENDMENTS`。整改方向可保留并已收敛至上方决策五，但“无损落盘”尚未由静态断言或真实宿主运行证据证明；本节为审查记录，不改变本 ADR 的 `PROPOSED` 状态与 `runtime_verified: false`。
- **证据边界**：事故描述及既有测试/体检结果来自用户提供的背景，未在红军审查回合重跑。源码检查确认新增正向规则进入技能正文，现有删正文变异测试验证的是正则匹配片段存在性；它不验证义务数量、ID、语义映射或写后保真。真实 Cline 长文写入仍为 `[UNKNOWN]`。
- **P0**：本次静态审查未确认必须回滚的 P0；但在真实写入验收通过前，不得宣称宿主运行时已实现无损写入。
- **P1（验收前须处理，全部纳入绑定 TU 阶段 5）**：
  1. 超长清单或单节没有二级拆分续写规则；清单本身超限时，“骨架写入完整清单”与单次载荷限制冲突。
  2. 哨兵没有唯一命中、相邻标题锚定和逐段回读要求；清零哨兵不代表替换正确。
  3. 缺少源义务逐 ID 对账，故 AC/KCP 可被模糊合并而仍通过现有存在性断言。
  4. 棕地任务缺少非源码规范来源不足时的裁决路径；不能将代码现状升格为规范，也不能把无 PRD/RFC 等同于停止所有分析。
  5. 生成器合法域修订无次数上限；反复过滤可能逃避两次同根因熔断，且可能洗白真实缺陷；排除输入须有独立于当前实现的规范依据。
  6. `ana-solo` 与 `bmad-solo` 的 PBT 触发范围不完全一致；须统一触发条件及 S 级/运维豁免边界与最低验证要求。
  7. 增量没有同步到绑定 TU/ADR 的验收契约及 `specs/governance/v5-context-manifest.yaml` 职责描述；约 3,500–4,000 字符门槛亦未说明整次操作载荷计量，不能作为跨宿主安全保证。
- **P2（一并纳入绑定 TU 阶段 5）**：反向静态禁词只覆盖已枚举集合，尚未覆盖 `editor`、`str_replace`、`edit_file` 等负向样例；BMAD 专用字段和未闭合哨兵检查须限定于活动 TU 或明确采用该契约的任务（防止普通文档示例误阻塞）；拆短长复句并明确不扩大授权，尤其不得覆盖 Plan 禁止代码/终端、Act Doc-Only 写完即停，同时消除“显式授权刷新 `_active.md` / `manifest`”时的规则自相矛盾。
- **最小修订方向**：超长清单/单节按唯一编号递归分段；每次只替换唯一哨兵，替换前核对唯一命中及相邻锚点、替换后立即局部回读；写前冻结编号义务，写后逐项核对 ID、条件、排除项和验证方法，合并须记录映射与依据，无法对账标 `PARTIAL/UNKNOWN`；同一根因最多一次生成域修订，排除输入须具独立规范依据，仍有争议即暂停并退回 Plan/用户裁决。用户明确确认的行为目标可作规范来源，未确认性质保持 `[HYPOTHESIS]`/`[UNKNOWN]`。写入块按宿主整次操作的全部输入留余量，上限未知或遭拒时继续拆小，不承诺固定通用字符阈值。
- **转正前运行验收**：由绑定 TU（`CRIT-08` / `KCP-07`）记录一个真实 Cline 长 TU 落盘用例（交由 Pi / 独立审查复核）：在隔离测试工作区中落盘含超限单节、约 20 项 KCP 及稳定 ID 的长 TU，**严禁使用终端或临时脚本补写**；留存写前真值与分段回执；写后确认哨兵全部且唯一消费，逐 ID 对账无遗漏/无授权模糊合并，YAML 可解析且检查项完整，并由独立审查者对照源文。权限阻止或未运行记为 `BLOCKED/UNKNOWN`；静态测试、文件存在或模型自述不替代此验收。

## 7. 2026-11-27 Cline 独立收敛评审与复核收口

- **评审来源**：Cline Plan 模式只读收敛评审会话 `1795746058434_63typ`（模型 `claude-opus-5.5`，全只读无副作用），并经本仓库本地 Git 与宿主指纹交叉复核；本节不改变本 ADR 的 `PROPOSED` 状态与 `runtime_verified: false`。
- **范围与契约收口裁决**：
  1. **Plan 写入路径最终收敛（U4）**：正式锁定 **路径 1（Plan 诚实降级输出正文 + 新开 Act 会话 `Doc-Only Save` 无损分片落盘）** 作为本 ADR 与绑定 TU 的唯一闭环基线；Cline Plan 是否放行 MCP（路径 2）与扩展自定义 Markdown 权限（路径 3）正式移出本 ADR 转正阻塞项，列为后续独立调研。
  2. **P1-6 谓词对称与 P1-3 断言微调（U5.1）**：补齐 `ana-solo.md` PBT 触发句对 `[SPEC-LOCKED]` 的显式呼应（与 `bmad-solo.md` 及 `v5-context-manifest.yaml` 完全对齐，消除跨段推理），并强化 `PER_ID_RECONCILIATION` 正向正则对“任何合并须”条件关系的锚定；不改动五大核心架构决策与 `bmad-v5-router.md`。
  3. **`KCP-05` 网关探针复用边界（U3）**：已复核 `dist/v5/bmad-v5-router.md` 相对基线 `bbbbaf4` 与 `2e3ee4d` 均为 0 改动；网关在线时优先补跑 1 次限时只读探针获取原始回执，网关离线时仅在原始回执可复核或用户明确接受基线摘要及覆盖边界时方可引用，否则保持 `BLOCKED/UNKNOWN`。
  4. **`KCP-07` 运行验收协议固化（U2）**：采用 **Plan 审阅冻结真值源 → 新开 Act 会话 `Doc-Only Save`** 真实端到端路径，于隔离目录 `/tmp/kcp-07-cline/<run-id>/` 使用约 15,000 Unicode 字符（含约 7,000 字符超限单节与冻结 ID `INV-01..08` / `AC-01..08` / `KCP-01..20` / `EX-01..09`）的 Golden Fixture 实测；防终端绕过以 Cline 本地会话日志（`~/.cline/data/sessions/<session_id>/<session_id>.messages.json`）+ 测试目录前后快照作为客观行为证据（明确披露不构成 OS 级防篡改密码学证明）；未解决超限错误或删减回退判 `FAIL`，单次触限后立即合规拆小且 100% 无损完成须单列记录为受控自适应重试。
  5. **宿主部署授权透明边界（U1）**：本地核验确认 `~/.local/share/bmad-solo/v5/manifest.json`（`installed_at: 2026-11-26T04:33:30Z`）三文件正文 SHA-256 与实际安装文件及 `dist/v5/` 一致，但因 TU 记录 `real_host_install_allowed: false`，不得改写历史冒充事前授权，须由用户在“显式记录事后追认（且 P1-6 微调编译后经二次确认重部署）”与“先回滚再按门禁重部署”之间拍板。
