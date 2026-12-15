---
schema_version: "1.0-draft"
task_id: "TU-20261207-LOCAL-SUBAGENTS"
instance_id: "inst-20261207-local-subagents-01"
contract_version: "2"
candidate_version: null
status: PROPOSED
session_id: "7401c8af-ee59-4222-b751-fe390ce8bd29"
scenario: structural
impact_tier: M
adr_file: "docs/adrs/ADR-20261207-version-agnostic-local-subagents.md"
parent_objective:
  objective_id: "OBJ-20261207-LOCAL-SUBAGENTS"
  expected_result: "在 dotfiles-bmad-solo 的 feat/v5-in-context-push 分支落地版本无关本地 2-Subagent 外挂（addons/veryfd-local-subagents/），以纯 Python 3.10 标准库 SSE 核心实现模式 A（固定 3 次串行盲审+匿名轮换仲裁，四支柱三层切分）与模式 B（Sonnet 5.5 纯叶节点编码 + 薄型有界上下文 + 临时 worktree 校验 + 两振总生成上限），在 main-vps1 的 Cline 环境下完成 P0 mock 验收、P1 端到端实测与 V5 零回归验证"
  source_ref: "docs/adrs/ADR-20261207-version-agnostic-local-subagents.md + 2026-12-07 三轮多模型对抗收敛与 Mode B 跨文件尽职调研"
inputs:
  - "docs/adrs/ADR-20261207-version-agnostic-local-subagents.md"
  - "docs/adrs/ADR-20261125-v51-pure-vibe-thin-router.md"
  - "scripts/dispatch_v5.sh"
  - "scripts/distill_v5_kernel.py"
  - "scripts/assemble_v5_context.py"
  - "tests/test_distill_v5_kernel.py"
  - "tests/test_dispatch_v5.py"
  - "tests/test_assemble_v5_context.py"
  - "/home/veryfd/.cline/data/settings/providers.json (只读核验字段结构，禁止修改或回显密钥)"
cs_specification:
  scope: >
    Phase 1 在 /home/veryfd/dotfiles-bmad-solo（分支 feat/v5-in-context-push）实现并验收版本无关 2-Subagent 外挂与 main-vps1 Cline 薄壳：
    1. 核心执行器（addons/veryfd-local-subagents/runner.py，纯 Python 3.10 标准库）：
       - 严格 SSE 解析器：仅消费 choices[0].delta.content、忽略 reasoning_content、拒收 tool_calls、要求 [DONE] 且非 finish_reason=length、禁 HTTP 重定向、POST 不自动重试、超时不确定态标为 UNKNOWN_OUTCOME；
       - 跨进程单写者互斥锁（同机在途请求 <= 1）、输入/响应/上下文硬上限（超限返回 BUDGET_EXCEEDED，零静默截断）；
       - 本机配置 ~/.config/veryfd-local-subagents/config.json 强制普通文件且权限 0600（不存密钥）；API Key 仅从 SUBAGENT_API_KEY 环境变量读取，脱敏保护日志与产物；
       - 模式 A（runner.py review）：固定 3 次串行 C 拓扑（Rev 1 盲审 A + Rev 2 盲审 B 代码层隔离 + Rev 3 去模型标签轮换顺序仲裁），默认 --profile bmad-rigor 精简模板，支持 --profile generic 与独立版本化的 --scenario invariants|backpressure|fault-injection；
       - 模式 B（runner.py patch）：Sonnet 5.5 纯叶节点单模型，薄型有界上下文清单，支持定点 MISSING_CONTEXT（占用生成预算）或原始 unified diff + SHA-256；基于 --base-ref（默认 HEAD）创建临时 git worktree 执行 git apply --check、原样应用与 shell=False 执行调用者提供的 --test-argv；全局总计最多 2 次叶节点生成（两振熔断），绝不自动改主工作树；
    2. 宿主薄壳（addons/veryfd-local-subagents/hosts/）：
       - cline/bridge.py：每次触发动态读取 ~/.cline/data/settings/providers.json 控制面 baseUrl 传入核心比对，同端点或解析失败即 fail-closed；
       - cline/SKILL.md 与 gemini/SKILL.md：采用模糊纯 Vibe 意图触发（正向语义意图 + 负向边界，不绑定僵硬固定黑话口令），分离外层调度与内层不可信文本，单回合至多 1 个外层工具调用，明确治理直通与询问边界；
    3. 独立受管分发入口（scripts/dispatch_addons.sh）：
       - 支持 --deploy / --doctor / --uninstall / --host cline|gemini|all / --home-dir <tmp>，将执行器核心部署至 <HOME>/.local/share/veryfd-local-subagents/（含 manifest.json 与 SHA-256 追踪），按 --host 同步各宿主全局 SKILL.md，绝不覆写用户 0600 config.json，绝不触碰 V4/V5 受管资产与 MCP 配置；
    4. P0 确定性自动化测试（addons/veryfd-local-subagents/tests/test_{sse,runner,workflows,dispatch_addons}.py）与 V5 零回归验证；
    5. P1 main-vps1 Cline 实测验收（通过 dispatch_addons.sh --deploy --host cline 同步并实测模式 A/B 唤醒与端到端回执，不触碰 rules/MCP/provider）。
  excludes:
    - "修改 bmad-suite-v4/、dist/v5/、bs.sh、scripts/dispatch_v5.sh、scripts/distill_v5_kernel.py 或 ~/.cline/rules/bmad-v5-router.md"
    - "触碰 ~/.gemini/ 下的任何 V4 资产或 ~/.cline/data/settings/cline_mcp_settings.json"
    - "引入第三方 Python 包、Node/npm、pi CLI 或 chrome-devtools-mcp 作为外挂核心运行依赖"
    - "实现 4/7 次条件复审分支、递归派生 Subagent 或自研多语言 AST 依赖图引擎"
    - "在未完成实测前实现 V4/Gemini/Roo 宿主适配或宣称跨宿主无缝通用"
    - "修改 specs/tasks/_active.md、docs/project-context.md、自动转正 ADR 或推送 Git 分支"
  outputs:
    - "scripts/dispatch_addons.sh"
    - "addons/veryfd-local-subagents/README.md"
    - "addons/veryfd-local-subagents/runner.py"
    - "addons/veryfd-local-subagents/hosts/cline/bridge.py"
    - "addons/veryfd-local-subagents/hosts/cline/SKILL.md"
    - "addons/veryfd-local-subagents/hosts/gemini/SKILL.md"
    - "addons/veryfd-local-subagents/tests/test_sse.py"
    - "addons/veryfd-local-subagents/tests/test_runner.py"
    - "addons/veryfd-local-subagents/tests/test_workflows.py"
    - "addons/veryfd-local-subagents/tests/test_dispatch_addons.py"
  acceptance_criteria:
    - "AC-01: 【版本与受管树零耦合】静态检查确认 addons/veryfd-local-subagents/ 不导入或修改 V4/V5 任何内部模块与脚本；V5 既有 19 项单测与 dispatch_v5.sh --doctor 返回 HEALTHY(0)，router 哈希零变化。"
    - "AC-02: 【端点 fail-closed 与凭据保护】bridge.py 动态读取 providers.json；同端点、缺失文件、非法 JSON、不可解析 URL、HTTP 重定向均在发请求前拒绝；config.json 权限非 0600 拒绝；sentinel 密钥绝不出现在 stdout/stderr/产物。"
    - "AC-03: 【SSE 协议与全局串行背压】mock 覆盖正常 [DONE]、分块/CRLF/心跳、缺 [DONE]、EOF 断流、finish_reason=length、畸形 JSON、tool_calls、仅 reasoning_content、超字节/上下文上限（BUDGET_EXCEEDED，零静默截断）与 POST 无重试；双进程屏障并发测试确认最大在途请求数为 1。"
    - "AC-04: 【模式 A C 拓扑机械隔离】stub 记录确认固定 3 次调用：前两次输入相同且互不含对方输出，第三次含原始输入与去标签轮换的两份初审；默认 bmad-rigor 精简、--scenario 独立版本化可追踪；缺轮或错误返回非零且不生成伪完整报告。"
    - "AC-05: 【模式 B 补丁完整性与两振硬上限】原始 unified diff 原样保存并复算 SHA-256；临时 worktree 先 git apply --check 后应用，主工作树零改动；仅 shell=False 执行 --test-argv；MISSING_CONTEXT 与 repair 合计总叶节点生成严格 <= 2 次。"
    - "AC-06: 【main-vps1 Cline 端到端实测】在 main-vps1 新开 Cline 会话实测唤醒模式 A 与模式 B，记录脱敏回执、工具调用次数、耗时与 fail-closed 验证结果，明确披露未验证边界（不宣称热重载或跨宿主通用）。"
kcp_verification:
  environment_ref: "main-vps1 / Linux / Python 3.10.12 / bash"
  checks:
    - check_id: KCP-01
      criterion_refs: [AC-02, AC-03]
      required: true
      verification_type: unit_test
      status: PLANNED_NOT_YET_CREATED
      command: "timeout 30s python3 -m unittest addons/veryfd-local-subagents/tests/test_sse.py addons/veryfd-local-subagents/tests/test_runner.py -v < /dev/null"
    - check_id: KCP-02
      criterion_refs: [AC-04, AC-05]
      required: true
      verification_type: unit_test
      status: PLANNED_NOT_YET_CREATED
      command: "timeout 30s python3 -m unittest addons/veryfd-local-subagents/tests/test_workflows.py -v < /dev/null"
    - check_id: KCP-03
      criterion_refs: [AC-01]
      required: true
      verification_type: unit_test
      status: AVAILABLE
      command: "timeout 30s python3 -m unittest tests/test_distill_v5_kernel.py tests/test_dispatch_v5.py tests/test_assemble_v5_context.py -v < /dev/null"
    - check_id: KCP-04
      criterion_refs: [AC-01]
      required: true
      verification_type: config_syntax
      status: AVAILABLE
      command: "timeout 15s ./scripts/dispatch_v5.sh --doctor --workspace /home/veryfd/dotfiles-bmad-solo < /dev/null"
    - check_id: KCP-05
      criterion_refs: [AC-06]
      required: true
      verification_type: e2e_manual_receipt
      status: PLANNED_NOT_YET_CREATED
      command: "Phase 1 在 main-vps1 Cline 新会话分别实测模式 A/B 唤醒与 fail-closed 拦截，并留存脱敏回执"
    - check_id: KCP-06
      criterion_refs: [AC-01, AC-02]
      required: true
      verification_type: unit_test
      status: PLANNED_NOT_YET_CREATED
      command: "timeout 30s python3 -m unittest addons/veryfd-local-subagents/tests/test_dispatch_addons.py -v < /dev/null"
authorization:
  granted_phase: "P0_IMPLEMENTATION_AND_DOC_SYNC"
  implementation_authorized: true
  adr_promotion_authorized: false
  git_commit_push_authorized: false
---

# TU-20261207-LOCAL-SUBAGENTS：版本无关本地 2-Subagent 外挂实施契约

- **状态**：`PROPOSED`（仅完成文档结晶落盘，尚未启动 P0 工程实施）
- **关联架构决策**：[ADR-20261207-version-agnostic-local-subagents.md](../../docs/adrs/ADR-20261207-version-agnostic-local-subagents.md)（`PROPOSED`）

## 阶段拆解（严格顺序推进）

1. **阶段 P0（内核 + Cline 薄壳 + 全套确定性 Mock 验收）**：
   - 核验本机 `~/.cline/data/settings/providers.json` 实际 JSON 字段结构（只读不回显密钥）；
   - 实现 `addons/veryfd-local-subagents/{runner.py,hosts/cline/bridge.py,hosts/cline/SKILL.md,README.md}`；
   - 实现并跑通 `KCP-01`、`KCP-02`、`KCP-03`（19/19 V5 零回归）、`KCP-04`（`HEALTHY`）。
2. **阶段 P1（`main-vps1` Cline 现场端到端验收）**：
   - 仅放置 `~/.cline/skills/veryfd-local-subagents/SKILL.md` 与 `0600` 本机配置，执行 `KCP-05`；
   - 复核 `KCP-03` 与 `KCP-04` 零回归，不触碰 `main`、rules 与 MCP。
3. **阶段 P2（后续独立排期，不阻塞 Phase 1）**：
   - 预注册拓扑（B vs C）与 `--scenario` Prompt 盲测消融；
   - 逐一核验 V4（Antigravity/Gemini/Roo）扫描边界与宿主适配。

## 待维护者实施前确认参数

- 请求/响应字节上限、仲裁上下文上限、单轮连接/读取/总超时与跨进程锁等待时限的默认配置值（当前暂定保守起点：单轮读取超时 `240s`、输入上限 `256 KiB`、锁等待 `10s`，实施 P0 前可调整）。
