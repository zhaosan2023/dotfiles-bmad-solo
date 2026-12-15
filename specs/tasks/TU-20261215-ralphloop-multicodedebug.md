---
schema_version: "1.0-draft"
task_id: "TU-20261215-RALPHLOOP-MULTICODEDEBUG"
instance_id: "inst-20261215-ralphloop-multicodedebug-01"
contract_version: "1"
candidate_version: null
status: PROPOSED
session_id: "15c10ca2-4976-45b4-8059-cadef99d99a1"
scenario: structural
impact_tier: L
adr_file: "docs/adrs/ADR-20261215-ralphloop-multicodedebug-and-runner-hardening.md"
---

# TU-20261215：Ralph Loop 多模型 Debug 与 Runner 加固实施计划

## 1. 目的与计划状态

- 本 Task Unit 将关联 ADR 的决策拆为可独立检查的 Phase 0 至 Phase 4。
- 本文状态为 `PROPOSED`；不表示实施已启动、代码已变更或任一验证已通过。
- 实施须遵循关联 ADR；若源码审计发现接口冲突或安全边界无法满足，应暂停相关阶段并更新决策，不得静默降级契约。
- 本文依据所提供的 ADR 原文编制；未取得并独立核对仓库源码，文件清单与宿主兼容性仍须在 Phase 0 确认。

## 2. 全局实施契约

- 每个候选均绑定启动时解析并冻结的 `<base_sha>`；候选操作、必需检查、最终补丁及补丁哈希须可追溯至同一基线。
- 默认拒绝脏工作树；显式脏快照须使用独立临时索引及 detached worktree，不得改写用户主工作树索引。
- 文件操作先整批校验，再在隔离 worktree 中事务式应用；拒绝越界路径、符号链接逃逸、冲突操作与不唯一 Search/Replace。
- 只有全部声明的必需检查实际执行且返回 0，才可报告 `SUCCESS` 并以 exit 0 结束。
- 缺失上下文、不可用检查、测试失败、无法判定、超时、预算耗尽、熔断及内部错误均不得映射为成功。
- 多模型阶段使用显式模型 ID，不可用时失败关闭；不得静默替换模型。候选通过门禁后立即停止。
- Debug 严格执行 Red Gate、冻结复现、级联修复、Green Gate；不可比或不可解析的测试结果须标记 `UNMEASURABLE`。
- 主控的失败停止要求先按 Skill 行为规范执行；未经宿主权限机制验证，不得声称主控已被技术性禁止写仓库或运行测试。

## 3. 变更边界与排除项

- 核心实现、测试与 Skill 变更限于 `addons/veryfd-local-subagents/` 及新增目录 `addons/veryfd-ralphloop-multicodedebug/`。
- 分发集成限于 `scripts/dispatch_addons.sh`；宿主入口仅限 Phase 0 确认并登记的 Gemini、Cline `SKILL.md` 实际目标文件。
- Phase 0 必须形成逐文件清单。现有源码文件名、宿主安装路径及 bridge 结构未由 ADR 原文提供；未核实前不得臆造路径或宣称兼容。
- 所有阶段均排除：
  - 不修改 V4/V5 核心受管树。
  - 不修改 `specs/tasks/_active.md`。
  - 不自动将 ADR 或本 Task Unit 转为已批准、已实现或已验证状态。
  - 不自动提交或推送 Git。
  - 不读取、写入、迁移或触碰用户 `0600 config.json`。
  - 不执行用户主工作树上的 `git reset --hard`，不自动合并主分支。
- 临时测试数据与部署目标必须位于独立临时目录；清理命令不得指向用户数据目录。

## Phase 0：接口、权限与安全边界核验

### 范围

- 只读检查 `addons/veryfd-local-subagents/`、其 `tests/`、`scripts/dispatch_addons.sh` 及 ADR 指定的宿主 Skill 安装目标。
- 建立实际文件清单，识别 Runner、模型请求、配置、状态恢复、`run_review()`、Gemini/Cline bridge 与部署入口的调用关系。
- 核实适配器模型 ID 解析、模型请求取消与超时、子进程超时、结果状态及退出码的现状。
- 核实 Gemini 与 Cline 对仓库写入、测试执行及 Skill 调用的权限；只记录可复核证据，不推断硬隔离。
- 确定读取单次字节上限、任务累计字节上限、单步超时及报告字段；若未能达成有效硬上限，自动补读不得启用。

### 交付物与门槛

- 交付逐文件变更清单、模块／调用接口图、宿主 Skill 实际目标路径清单及未决风险记录。
- 每项兼容性结论须注明源码或可执行验证依据；无法核实的项目明确标为未验证。
- 门槛：清单未锁定、宿主目标路径未知或必要预算未定义时，不进入相应实现；不得以占位路径执行部署。

### 验证命令

```sh
git status --short
find addons/veryfd-local-subagents -maxdepth 4 -type f -print
sed -n '1,240p' scripts/dispatch_addons.sh
```

- 上述命令用于盘点，不构成兼容性、权限或运行行为验证；须结合 Phase 0 发现的实际入口继续审阅。

### 排除项

- 不修改生产代码、宿主 Skill、配置或分发文件；不调用模型，不部署 addon。
- 不编辑 ADR 状态、`specs/tasks/_active.md` 或用户配置。

## Phase 1：冻结基线、隔离候选与事务式文件操作

### 范围

- 实现文件限定于 Phase 0 锁定的 Runner 源文件，位于 `addons/veryfd-local-subagents/`。
- 测试新增或修改限定于 `addons/veryfd-local-subagents/tests/`；至少覆盖基线／快照、文件操作预检、事务回滚与成功门禁。
- 不新增另一套 Runner；共享内核仍由 `addons/veryfd-local-subagents/` 提供。

### 交付物与契约检查点

- 解析 `--base-ref` 并冻结 `<base_sha>`；默认拒绝脏树。`--snapshot-dirty` 使用独立临时 `GIT_INDEX_FILE`，按 ADR 顺序创建快照 commit 与 detached worktree。
- 快照前后检测工作树状态变化；失败时清理临时索引、锁文件及登记的 worktree，不改写用户索引，不执行危险对象删除。
- 结构化操作支持唯一匹配的 Search/Replace、新建、覆盖、显式删除；先整批校验路径、目标类型、符号链接边界、重复路径及冲突，再执行。
- 应用失败须回滚整批；raw diff 兼容路径遵循同一隔离、预检与回滚边界。
- 从候选与冻结基线生成标准 diff，并记录实际验证候选对应的补丁哈希。
- 仅全部必需检查实际执行且返回 0 才允许 `SUCCESS`／exit 0；结果记录状态、停止原因、基线、候选／补丁哈希、实际命令及退出码、日志位置。

### 阶段验证

```sh
python3 -m unittest discover -s addons/veryfd-local-subagents/tests -v
```

- 测试须包含零次／多次匹配、重复或冲突路径、越界与符号链接逃逸、目标类型不符、整批失败回滚、脏快照及快照清理。
- 测试须证明未执行必需检查、`MISSING_CONTEXT`、补丁应用失败和测试失败均非成功状态。
- 验证须检查主工作树索引未被改写；不得将仅有单元测试通过表述为完整 E2E 通过。

### 排除项

- 不修改 `scripts/dispatch_addons.sh`、宿主 Skill、新 addon 目录或核心受管树。
- 不提交快照到用户分支，不自动合并、提交或推送。

## Phase 2：多模型级联、预算与 Debug 状态机

### 范围

- 实现限定于 Phase 0 锁定的共享 Runner 文件，位于 `addons/veryfd-local-subagents/`。
- 测试限定于 `addons/veryfd-local-subagents/tests/`；按现有测试组织增补级联、预算、解析及 Debug Gate 测试。
- 不在本阶段引入 Memory 自动选模或宿主安装逻辑。

### 交付物与契约检查点

- 实现 M1 `gpt-6.2-astra`、M2 `claude-sonnet-5.5`、M3 `claude-opus-5.5` 的显式配置与逐一预检；不可用即失败，不静默替换。
- M1、M2、M3 默认轮次分别不超过 2 轮，合计不超过 6 轮；候选均关联冻结基线，通过门禁即停止；M3 可产出最终补丁，但须走同一应用与验证流程。
- 实现默认 `600s` 任务 deadline，覆盖模型调用、上下文补读与测试；配置并记录单次请求和子进程超时。deadline 到期后不启动新读取、调用或测试。
- 上下文补读与修复轮次分别计数；每角色最多补读 3 次，执行白名单、符号链接、单次及累计字节限制。上限未配置时禁用自动补读。
- 实现 Python `pytest`／`unittest` 结果解析与通用退出码回退；仅集合指纹一致、收集可比且解析可靠时比较 `failed + errors`。
- 集合变化、解析异常或非零退出但失败数为零时标记 `UNMEASURABLE`；不得推断进展或成功。
- Debug 依序实施 Red Gate、冻结复现、级联修复、Green Gate；排除测试收集失败及环境错误作为目标复现证据。

### 阶段验证

```sh
python3 -m unittest discover -s addons/veryfd-local-subagents/tests -v
```

- 覆盖模型不可用、预算耗尽、超时、上下文缺失、格式错误、可应用但语法错误补丁、失败测试、集合变化、不可测结果、重复失败及无进展停止。
- 以受控假适配器验证级联和停止条件；测试不得依赖未经确认可用的真实模型端点。
- 有效修复通过全部门禁须停止后续调用；所有负向场景均不得返回 `SUCCESS` 或 exit 0。

### 排除项

- 不自动选择模型，不将外部效果或成本数据当作本地保证。
- 不启动未定义字节上限的自动补读，不宣称 worktree 是操作系统沙箱。

## Phase 3：Skill 契约与 addon 分发集成

### 范围

- 修改 `addons/veryfd-local-subagents/` 中 Phase 0 确认的 Skill 与 Runner 入口文件；保留现有三模型 `review` 契约。
- 新增 `addons/veryfd-ralphloop-multicodedebug/`，至少包含该 Skill 的 `SKILL.md` 与调用共享 Runner 所需的最小入口文件。
- 仅在 Phase 0 明确锁定的宿主目标文件中修改 Gemini、Cline `SKILL.md`；目标路径未核实则不改宿主文件，不声称该宿主已支持。
- 修改范围可包含 `scripts/dispatch_addons.sh`；其参数和部署行为须以 Phase 0 对当前实现的审计为准。

### 交付物与契约检查点

- `veryfd-local-subagents` 提供单模型只读 `inspect`：不得产出补丁、写仓库或宣称测试通过；三模型 `review` 行为保持不变。
- 新 Skill 说明复杂任务调用、共享 Runner 约束、非成功即停止、不得由主控代写产品代码／改测试／代跑测试包装成功，以及补丁变化后必须重验。
- 两个 Skill 调用同一 Runner；不得复制 Runner 或要求主控手工维护 M1→M2→M3 状态机。
- 分发脚本仅按确认后的目标同步 Gemini 与 Cline 内容；报告宿主限制及未验证权限边界。

### 阶段验证

```sh
python3 -m unittest discover -s addons/veryfd-local-subagents/tests -v
tmp_home="$(mktemp -d)"
./scripts/dispatch_addons.sh --deploy --host all --home-dir "$tmp_home"
rc=$?
rm -rf "$tmp_home"
exit "$rc"
```

- 部署命令以空临时 home 为目标，不触碰用户安装目录；若 Phase 0 确认现有脚本参数不匹配，须先记录并修订命令或脚本设计，不得假称已运行。
- 对临时部署结果核对两个宿主入口内容、Skill 可见性、`inspect` 只读说明及共享 Runner 路径。
- 只有在各宿主可执行验证完成后，才可报告 Gemini 与 Cline 分发兼容；文档约束不能替代宿主权限验证。

### 排除项

- 不修改 V4/V5 核心受管树，不部署到用户 home，不触碰 `0600 config.json`。
- 不宣称 Skill 指令本身构成宿主级写入或执行权限隔离。

## Phase 4：端到端验收、恢复与交付评估

### 范围

- 修复仅限前述 addon、其测试、`scripts/dispatch_addons.sh` 及 Phase 0 登记的宿主 `SKILL.md`。
- 验收材料限于可复核的测试结果、运行摘要、日志位置、已知限制及剩余风险；不新增自动集成或自动路由范围。

### 交付物与契约检查点

- 验证中断与恢复不会把未验证候选、未执行检查或旧补丁哈希误报为成功。
- 验证最终补丁哈希对应实际通过门禁的候选；报告列出真实执行的检查、退出码、预算消耗、停止原因及日志位置。
- 完成端到端负向与正向场景验收；自动测试仅在隔离候选中执行，且明确其不等同于操作系统沙箱。
- 若启用低敏感度统计，仅记录 V1 运行信息；不用于自动模型选择。V2 路由或授权集成须另立评估与审批。

### 阶段验证

```sh
python3 -m unittest discover -s addons/veryfd-local-subagents/tests -v
tmp_home="$(mktemp -d)"
./scripts/dispatch_addons.sh --deploy --host all --home-dir "$tmp_home"
rc=$?
rm -rf "$tmp_home"
exit "$rc"
```

- 另按 Phase 0 确认的入口执行隔离端到端场景，记录命令、退出码、候选／补丁哈希及日志；不得以计划命令替代实际执行证据。
- 验收覆盖失败恢复、deadline 到期、模型不可用、必需检查未运行、Debug 不可测及最终 Green Gate。
- 任何检查未执行或结果不可靠，均保持非成功状态；未经验证的功能和宿主权限结论明确列为未验证。

### 排除项

- 不自动转正 ADR，不自动修改 `specs/tasks/_active.md`，不自动提交／推送 Git。
- 不自动合并主分支，不依据本阶段运行统计启用 V2 Memory 路由。

## 4. 完成条件与未决事项

- Phase 0 至 Phase 4 的门槛逐项留存证据；各阶段命令实际执行后记录真实结果，不预填“通过”。
- 所有失败路径均不能得到 `SUCCESS`／exit 0；候选与最终补丁可追溯到同一冻结基线。
- `inspect` 只读、原 `review` 契约保持、两个 Skill 共用 Runner；宿主分发与权限结论仅按实际验证范围陈述。
- 当前未提供完整仓库源码、宿主 `SKILL.md` 实际路径、现有 Runner 接口或部署脚本实现；这些均须 Phase 0 核验，本计划不宣称已兼容。
- 上下文累计字节上限、单步超时值、事务回滚实现及宿主权限边界尚待实施前确认；未确认的门槛不得通过弱化状态或默认成功绕过。