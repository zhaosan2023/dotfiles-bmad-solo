---
adr_id: "ADR-20261207-VERSION-AGNOSTIC-LOCAL-SUBAGENTS"
status: PROPOSED
date: "2026-12-07"
owner: "项目维护者"
task_file: "specs/tasks/TU-20261207-local-subagents.md"
scenario: structural
impact_tier: M
runtime_verified: "not_yet_verified (Phase 1 implementation and main-vps1 Cline E2E pending)"
session_id: "7401c8af-ee59-4222-b751-fe390ce8bd29"
authorization: "2026-12-07 用户指令：'/bmad-solo 使用外挂单模型sonnect5.5 来完成 2: 更新文档 + 启动 P0 工程实施'（修订受管分发与纯 Vibe 模糊触发，并启动 P0 实现与隔离单测，不触碰真实宿主目录、_active.md、project-context.md 或 Git 推送）"
---

# ADR-20261207：版本无关本地 2-Subagent 外挂集成架构（盲审三模型收敛 + 单模型编码辅助）

- **状态**：`PROPOSED`（待实施验收与人类维护者转正裁决）
- **日期**：2026-12-07
- **决策所有者**：项目维护者
- **关联任务契约**：[TU-20261207-local-subagents.md](../../specs/tasks/TU-20261207-local-subagents.md)
- **前置多模型对抗收敛依据**：
  - 架构与版本无关裁决（Rev 1 `claude-sonnet-5.5:academic` → Rev 2 `gpt-6-astra:academic` → Rev 3 `claude-opus-5.5:academic`）；
  - 拓扑与四支柱落位专项裁决（Rev 1 `claude-sonnet-5.5:academic` → Rev 2 `gpt-6-astra:academic` → Rev 3 `claude-opus-5.5:academic`）；
  - Mode B 跨多文件上下文探索尽职调研（Rev 1 `claude-sonnet-5.5:academic` → Rev 2 `gpt-6.2-astra` → Rev 3 `claude-opus-5.5:academic`）。

---

## 1. 背景与一手取证事实 (`[FACT]`)

1. **工具职责错位与控制面自锁风险**：
   - 在 `main-vps1` 上，Cline 通过第三方 OpenAI 兼容网关（`aurora2api`）运行；此前让 Cline 通过 `chrome-devtools-remote` MCP 操控无头 Chromium 模拟点击网页模型，会产生约 25–40 次高噪音 DOM 工具往返，放大 `<tool_call>` 并发拼接丢包与上下文膨胀停机风险。
   - `chrome-devtools-remote` 应回归其不可替代的场景（剖析未知网页 DOM、Console 与 Network Payload）；对协议已完全透明的本地 API 网关，外挂 Subagent 应采用零浏览器、零重依赖的直连执行器。
2. **`main-vps1` 当前双网关与 V4/V5 扫描边界**：
   - 本机实测：Cline 控制面 `~/.cline/data/settings/providers.json` 当前指向 `http://127.0.0.1:8280/v1`，本地数据面 `http://127.0.0.1:8080/v1` 可用（已暴露 `claude-sonnet-5.5`、`claude-opus-5.5`、`gpt-6.2-astra`、`gpt-6.2-sol` 及 `:academic` 变体）。
   - V5 源码核验：`scripts/dispatch_v5.sh` 的 `_scan_skills_dir` 仅拦截相对路径包含 `ana-solo` 或 `bmad` 的技能文件；`scripts/distill_v5_kernel.py` 仅审计 `dist/v5/*`、`scripts/assemble_v5_context.py` 与 `specs/governance/v5-context-manifest.yaml`。
   - V4 源码核验：`bs.sh` 与 `scripts/deployment_source.py` 仅管理 `bmad-suite-v4/` 清单资产，明确保护未知第三方技能与文件。

---

## 2. 架构决策

### 决策一：分层版本无关、独立受管分发与纯 Vibe 模糊触发
- **内核层严格版本无关**：外挂 CLI、SSE 协议、配置格式与产物契约不导入、不调用、不回调 V4 或 V5 任何内部模块，位于独立目录 `addons/veryfd-local-subagents/`。
- **三轨并列受管分发（不靠 LLM 手工部署）**：外挂随 `dotfiles-bmad-solo` 统一版本管理与发布，但通过独立脚本 `./scripts/dispatch_addons.sh`（支持 `--deploy`、`--doctor`、`--uninstall`、`--host cline|gemini|all`、`--home-dir <tmp>`）完成执行器核心（`~/.local/share/veryfd-local-subagents/`，含 `manifest.json`）与对应宿主全局 `SKILL.md` 的自动同步与精确卸载；绝不覆写用户本机 `0600` 的 `config.json`。
- **零侵入既有受管树**：严禁进入 `bmad-suite-v4/` 与 `dist/v5/`；不修改 `bs.sh`、`scripts/dispatch_v5.sh`、`scripts/distill_v5_kernel.py`、`~/.cline/rules/bmad-v5-router.md` 与 `cline_mcp_settings.json`；命名避开 `bmad` / `ana-solo`。
- **纯 Vibe 模糊意图触发**：宿主 `SKILL.md` 不绑定僵硬固定黑话口令，而是通过“正向自然语义意图（多模型交叉评审收敛 / 单模型委托出 diff 与隔离验证）+ 负向边界（普通问答、常规小改、未知网页 DOM/Network 调试不触发）”实现模糊语义匹配。
- **宿主薄壳分阶段实测**：Phase 1 先在 `main-vps1` 的 Cline 上完成 P0/P1 端到端实测；Antigravity/Gemini 技能薄壳随 `dispatch_addons.sh --host gemini` 一并具备受管同步能力，但跨宿主运行时行为仍须逐宿主实测后才可宣称验收。

```text
scripts/
└── dispatch_addons.sh     # 外挂独立受管生命周期入口（--deploy/--doctor/--uninstall/--host）

addons/veryfd-local-subagents/
├── README.md
├── runner.py              # Python 3.10 标准库核心（SSE、跨进程锁、模式 A/B 编排）
├── hosts/
│   ├── cline/
│   │   ├── bridge.py      # 动态读取 providers.json 控制面 URL，fail-closed 防自锁
│   │   └── SKILL.md       # 纯 Vibe 模糊触发 Cline 技能薄壳
│   └── gemini/
│       └── SKILL.md       # 纯 Vibe 模糊触发 Antigravity/Gemini 技能薄壳
└── tests/
    ├── test_sse.py        # SSE 分块/CRLF/心跳/[DONE]/断流/tool_calls 拒绝测试
    ├── test_runner.py     # 0600 权限、密钥脱敏、跨进程锁、同端点 fail-closed 测试
    ├── test_workflows.py  # 模式 A 盲审隔离、模式 B worktree/两振熔断测试
    └── test_dispatch_addons.py # 隔离 HOME 下 deploy/doctor/uninstall 生命周期测试
```

### 决策二：纯 Python 3.10 标准库直连 SSE + 动态同端点防自锁
- 执行器仅用 Python 3.10 标准库直连目标网关 `/v1/chat/completions`（`stream=true`、`n=1`），不依赖 `pi` CLI、第三方 Python 包、MCP 或模型工具。
- **纯叶节点硬边界**：请求体严禁带 `tools` / `tool_choice`；响应若出现 `tool_calls` 按协议错误拒收；仅消费 `choices[0].delta.content`（忽略 `reasoning_content`）；必须完整收到 `[DONE]` 且非 `finish_reason=length` 才算成功；POST 失败不自动重试（网络不确定态记为 `UNKNOWN_OUTCOME`）。
- **防自锁与凭据安全**：
  - `hosts/cline/bridge.py` 每次触发时动态读取 `~/.cline/data/settings/providers.json` 的有效控制面 URL，交由内核与目标端点规范化比对；端点相同、文件缺失、解析失败或收到 HTTP 重定向（禁止自动跟随）均 **fail-closed 拒绝**。
  - 本机配置 `~/.config/veryfd-local-subagents/config.json` 强制普通文件且权限 `0600`（不存密钥）；API Key 仅从 `SUBAGENT_API_KEY` 环境变量读取，严禁写入配置、Prompt、日志或产物。
  - 跨进程单写者互斥锁覆盖单次 POST/响应流，确保同机在途请求数 `<= 1`。

### 决策三：模式 A 拓扑——候选 C（固定 3 次串行：2 份盲化独立初审 + 1 次匿名轮换仲裁）
- **固定 3 次串行单飞（零条件分支、零 JSON 流程控制）**：
  1. **盲审 A（Rev 1）**：仅接收原始输入材料（预期模型 `claude-sonnet-5.5:academic`）；
  2. **盲审 B（Rev 2）**：仅接收同一份原始输入材料，**代码层机械隔离不传入 Rev 1 输出**（预期模型 `gpt-6.2-astra` / `:academic`）；
  3. **终审仲裁（Rev 3）**：接收原始输入 + 去除模型身份标签且轮换呈现顺序的两份初审（预期模型 `claude-opus-5.5:academic`），对照原始证据裁决共识、冲突与潜在共同遗漏，不按多数票定论。
- **不静默降级**：任一轮断流、协议错误或仲裁组合输入超出配置上限时立即返回非零状态，严禁静默裁剪或退化为少轮裁决。

### 决策四：四支柱（PBT + 背压 + DST + 门禁收敛）三层切分，对齐未来盲测消融
1. **`runner.py` 代码硬门禁（零散文）**：请求上限、跨进程单写者锁、禁止重定向、超时与字节/token 硬上限、SSE 完整性、补丁检查顺序、两振熔断计数、权限校验与结构化运行记录。
2. **默认 `bmad-rigor` 精简核心 Prompt**：仅要求结论、证据分层（`[FACT]` / `[INFERENCE]` / `[UNKNOWN]`）与和任务相称的验收条件，允许“无适用反例/专题”，避免小修改或文档评审编造伪风险与伪测试；另提供 `--profile generic` 仅替换提示模板，绝不放宽代码安全门禁。
3. **按需 `--scenario` 专题 Prompt 扩展**：`invariants`（性质/不变量审查与最小反例）、`backpressure`（容量/缓冲/超时/熔断）、`fault-injection`（可复现断流/超时/竞态/锁隔离测试）。各模板模块独立版本化并记录启用状态，供后续 P2 盲测消融评估净收益。

### 决策五：模式 B 编码辅助——扁平深度=1、自底向上收敛与轻上下文闭环
- **严禁递归派生 Subagent**：唯一编排者为深度 0 的 Cline 主控（推荐控制面模型 `claude-sonnet-5.5`，待 `gpt-6.2-sol` 实测工具稳定性后再评估切换）；所有编码 Subagent 恒为深度 1 的纯叶节点（默认 `claude-sonnet-5.5` 标准版）。大任务先自顶向下拆成扁平有序原子步（修改文件 `> 5` 作为优先拆单警报），再自底向上逐个原子步收敛验证。
- **轻量上下文收集（不自研多语言 AST 引擎）**：1 次批量检索（`search_codebase` / `rg` / `git grep`） + 薄型有界组装（显式记录省略项与原因，目标全文或关键契约超硬预算直接返回 `BUDGET_EXCEEDED` 拆单，零静默截断）。
- **两振总生成硬上限与隔离 worktree 验证**：
  - 第 1 次叶节点只能返回原始 unified diff 或定点 `MISSING_CONTEXT`（禁泛泛索要、禁边猜边吐 diff）；
  - `MISSING_CONTEXT` 占用 1 次生成预算，**全局总计最多 2 次叶节点生成**（1 次定点补喂 + 1 次出 diff，或 1 次出 diff + 1 次 `repair`）；
  - 执行器原样保存 diff 字节与 SHA-256，在基于 `--base-ref`（默认 `HEAD`）的临时 `git worktree` 中先 `git apply --check` 再应用，以 `shell=False` 运行调用者提供的可信 `--test-argv`（严禁执行模型生成的命令）；绝不自动修改主工作树。

---

## 3. 被否决候选与可逆接缝

| 被否决候选 | 否决原因 |
| :--- | :--- |
| **4/7 次平行初审 + 条件复审** | 并发与单写者网关冲突、串行 7 次耗时过长、强依赖模型吐出可机解析的 `verdict` JSON 决定加轮。 |
| **Rev 1 → Rev 2 → Rev 3 串行递进作为默认** | Rev 2 已阅读 Rev 1 输出，靠提示词写“先独立分析”无法机械恢复盲审隔离；C 同样固定 3 次串行但可在代码层机械保证初审隔离。 |
| **把完整四支柱硬塞进所有任务的默认 Prompt** | 在简单文档/小 Bug 任务上易诱发模型为凑格式编造假测试与过度设计，且不利于未来盲测消融归因。 |
| **封装 `pi` CLI 或维护双后端** | 引入外部 CLI 版本与静态模型列表漂移耦合（如网关升级 `gpt-6.2-astra` 时本地 `models.json` 未同步）。 |
| **自研多语言 AST 依赖图打包器** | 维护成本高且仍无法覆盖动态注册/反射/隐式配置；先以批量文本检索 + 薄型有界组装 + 隔离编译/单测抓静态漏项为主。 |
| **递归派生子 Subagent / 开放主工作树自由写盘** | 破坏纯叶节点无工具边界，引入多轮 `<tool_call>` 故障与跨进程锁死锁风险。 |

- **可逆接缝**：整个外挂独立位于 `addons/veryfd-local-subagents/`，移除该目录及本机 `~/.config/veryfd-local-subagents/`、`~/.cline/skills/veryfd-local-subagents/` 即可零残留回滚，对 V4 与 V5 零影响。

---

## 4. 不变量账本

### `[SPEC-LOCKED]`（本提案拟锁定设计）
- `INV-01`: 外挂位于 `addons/veryfd-local-subagents/`，Phase 1 仅适配 Cline；内核与 V4/V5 完全解耦，不触碰受管目录与脚本。
- `INV-02`: 模式 A 固定 3 次串行（2 盲审 + 1 匿名轮换仲裁），模式 B 固定 Sonnet 5.5 单模型、临时 worktree 原样检查应用与总计最多 2 次叶节点生成。
- `INV-03`: 配置权限严格 `0600`，密钥仅经 `SUBAGENT_API_KEY` 传入；默认 `bmad-rigor` 精简模板，专题扩展按 `--scenario` 显式启用。
- `INV-04`: 严禁递归派生 Subagent（调用深度恒为 1）；大任务通过扁平拆单自底向上逐个收敛。

### `[CODE-BOUNDARY]`（实现与测试必须兑现）
- `CB-01`: `bridge.py` 每次动态读取 `providers.json` 控制面 URL 并 fail-closed；禁止 HTTP 重定向。
- `CB-02`: SSE 严格仅消费 `delta.content`、拒收 `tool_calls`、必见 `[DONE]` 且非截断、POST 不重试、超时不确定态显式标为 `UNKNOWN_OUTCOME`。
- `CB-03`: 跨进程单写者互斥锁确保同机在途请求 `<= 1`；请求/响应/上下文超限显式失败（`BUDGET_EXCEEDED`），零静默截断。
- `CB-04`: 临时 worktree 原样 diff 与 SHA-256 复算、先 `git apply --check` 后应用、`shell=False` 执行 `--test-argv`、日志与产物脱敏零密钥。

### `[UNKNOWN]`（待实施前确认或实测）
- `UNK-01`: 请求/响应字节上限、上下文上限、连接/读取/总超时与锁等待时限的具体数值待维护者结合 `8080` 网关实测敲定。
- `UNK-02`: C 相对 B 的缺陷召回/误报净收益，以及各 `--scenario` 专题模板的净收益，在 P2 盲测消融完成前不得宣称“已证明更优”。
- `UNK-03`: `gpt-6.2-sol` 在 Cline 控制面下的真实工具调用稳定性，以及 V4 宿主（Antigravity/Gemini/Roo）的独立适配边界尚待后续实测。
