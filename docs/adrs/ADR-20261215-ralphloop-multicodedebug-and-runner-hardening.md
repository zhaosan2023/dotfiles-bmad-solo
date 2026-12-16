---
adr_id: "ADR-20261215-RALPHLOOP-MULTICODEDEBUG-AND-RUNNER-HARDENING"
status: PROPOSED
revision: "3"
date: "2026-12-16"
owner: "项目维护者"
task_file: "specs/tasks/TU-20261215-ralphloop-multicodedebug.md"
scenario: structural
impact_tier: L
runtime_verified: "partial (ADR 记载 Phase 1-4 unit tests passed，未独立复核；上下文构造器与 cascade CLI 闭环待验证)"
session_id: "15c10ca2-4976-45b4-8059-cadef99d99a1"
authorization: "依据 2026-12-15 提案、2026-12-16 三模型审计裁决及本次修订要求；本文件是方案文档，不授权修改生产代码。"
---

# ADR-20261215：Ralph Loop 多模型 Debug 与 Runner 加固

## 状态、范围与证据边界

- **状态：** `PROPOSED`。本文记录拟采纳的架构决策，不代表整体方案已实现、兼容或可发布。
- **范围：** 双外挂 Skill、共享 Runner、确定性上下文构造、结构化文件编辑、多模型级联、测试门禁、诊断回传及分阶段实施。
- **目标路径：** `docs/adrs/ADR-20261215-ralphloop-multicodedebug-and-runner-hardening.md`。
- 当前材料未包含完整旧版 ADR、完整仓库源码或完整 TU 正文；本文不据此断言现有实现缺失或接口兼容。
- 已有摘录显示 Runner 提示要求模型返回 raw unified diff；未能据此确认模型调用前存在完整扫描、预算选块及上下文组装闭环。
- `max_arbitration_bytes` 的摘录表现为超限拒绝检查，不能证明它执行上下文裁剪或覆盖完整 HTTP 请求。
- `SafeContextReader` 的读取限制不等同于首轮静态扫描器，也不能单独证明其接入真实 CLI。
- Phase 1–4 测试通过是既有 ADR 记载，尚无原始命令、退出码及日志供独立复核；不得推断端到端闭环已通过。

## 决策一：双外挂 Skill，共享 Runner 内核

1. 保留并加固 `veryfd-local-subagents`，提供确定性单模型编码、三模型交叉评审及只读走查入口 `inspect`。
2. `inspect` 不产出补丁，不得把静态检查或模型意见表述为测试通过。
3. 新增独立外挂 Skill `veryfd-ralphloop-multicodedebug`，用于复杂长任务、多模型级联编码及 Debug。
4. 两个 Skill 复用 `addons/veryfd-local-subagents/` 下的确定性 Runner 内核；不得复制第二套 Runner，也不得由主控手工维持 M1→M2→M3 状态机。
5. 双宿主 `veryfd-ralphloop-multicodedebug/SKILL.md` 必须指向真实入口 `runner.py cascade`，不得用伪代码或仅调用内部函数替代。
6. `./scripts/dispatch_addons.sh` 的目标行为须兼容 Gemini 与 Cline；宿主兼容性和权限边界须在实施阶段审计验证。
7. `patch`、`repair` 或级联任务未返回 `SUCCESS` 时，主控停止，不得代改产品代码或测试以包装成功；补丁变化会使先前验证失效，必须重新验证。

## 决策二：固定基线、隔离候选与脏工作树快照

1. 启动时解析 `--base-ref` 并冻结不可变 `<base_sha>`；上下文、候选、测试及最终补丁均须可追溯到该基线。
2. 默认拒绝脏工作树。启用 `--snapshot-dirty` 时，快照表示启动时有效的工作树状态，不保留 staged 与 unstaged 的原有区分。
3. 脏快照在独立临时 `GIT_INDEX_FILE` 中依次执行 `git read-tree <base_sha>`、`git add -A`、`git write-tree`、以 `<base_sha>` 为 parent 的 `git commit-tree`，再从快照 commit 建立 detached worktree。
4. 快照只包含 Git 操作实际纳入的内容；`.gitignore` 不构成敏感信息过滤保证，已跟踪敏感文件仍可能进入快照。
5. 快照期间不支持并发修改；Runner 比较快照前后状态，发现变化则中止并清理可清理资源，但不承诺阻止所有未受协作锁约束的外部写入。
6. 失败时清理临时索引、锁文件及已登记的临时 worktree；不得改写用户主工作树索引，也不得为清理而危险删除不可达 Git 对象。

## 决策三：前置确定性静态扫描仪

1. 模型调用前由本地扫描仪生成稳定顺序的上下文包；不得将扫描 worktree 或逐行读取文件转交给主控对话。
2. V1 使用纯 Python 3.10 标准库。Python 源码可用 `ast` 提取符号、导入及行范围；其他语言仅作明确标注的文本或路径检索。
3. 固定装填优先级为：任务指定目标路径、最新失败 Traceback 定位窗口、目标代码、相关测试、Python 一跳本地 import、确定性词法命中。
4. 同优先级采用稳定排序并记录排序及命中规则；确定性不代表语义无损，也不保证找到所有动态依赖。
5. Traceback 窗口取最新失败记录中最内层可定位的项目内帧，并包含对应源文件从 `max(1, 行号-20)` 到 `min(文件行数, 行号+20)` 的行；无法解析或无法定位时记录原因，不伪造位置。
6. **必需内容**定义为：任务指定的目标文件（目标文件全文）、可解析的最新失败 Traceback 定位窗口，以及调用方通过 `--test-argv` 显式指定的测试文件（文件全文）。无失败记录时不产生 Traceback 必需项。
7. 测试清单仅来自调用方显式传入的 `--test-argv`；不得以自动发现、扫描命中或默认测试集替代。无法从参数确定测试文件时记录解析结果，不得宣称该文件已纳入清单。
8. Python 一跳 import 仅解析本地可定位的直接导入，不递归扩展；动态导入、反射、配置驱动关联及非 Python 语义依赖不在 V1 完整性保证内。
9. 扫描仪上下文包默认目标预算为 **64 KiB（65,536 字节）**，硬上限为 **96 KiB（98,304 字节）**；UTF-8 字节数以最终包的实际序列化内容计算，不含 BOM。
10. 该预算只统计扫描仪生成的上下文包 UTF-8 字节数；完整 HTTP 请求正文大小是独立指标，须分别记录，不得把上下文包预算称为请求正文预算或 Token 限额。
11. 先计算包含全部必需内容的上下文包实际字节数：不超过 64 KiB 时按固定优先级装填可选内容；超过 64 KiB 且不超过 96 KiB 时，允许扩展至必需包实际大小、停止装填可选内容，并记录 `budget_expanded: true`。
12. 必需包超过 96 KiB 时，调用模型前以 `CONTEXT_BUDGET_EXCEEDED` 失败；不得截断必需内容后继续请求。必需内容无法解析或定位时，记录具体失败项并在调用模型前失败。
13. 审计清单至少记录必需项、选中文件及行范围、选择和排除原因、解析失败、上下文包 UTF-8 字节数、实际请求正文 UTF-8 字节数（可得时）、预算值及 `budget_expanded`。
14. 保留有上限的批量 `MISSING_CONTEXT` 兜底；批次数或请求预算须显式设定有限上限，未配置时禁用补读。
15. V1 不使用 0/1 背包、tree-sitter 或 tiktoken；BM25/TF-IDF、增量索引、依赖分组及分桶 DP 留待固定任务集测量后决策。

## 决策四：封闭 JSON 编辑契约与写盘边界

1. 模型编辑输出和 Runner 执行入口共用以下 JSON Schema（Draft 2020-12）；操作对象按 `op` 选择唯一形态，未知字段一律拒绝。

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "additionalProperties": false,
  "required": ["summary", "operations"],
  "properties": {
    "summary": { "type": "string" },
    "operations": {
      "type": "array",
      "minItems": 1,
      "items": {
        "oneOf": [
          {
            "type": "object",
            "additionalProperties": false,
            "required": ["op", "path", "content"],
            "properties": {
              "op": { "const": "create" },
              "path": { "$ref": "#/$defs/path" },
              "content": { "type": "string" }
            }
          },
          {
            "type": "object",
            "additionalProperties": false,
            "required": ["op", "path", "content"],
            "properties": {
              "op": { "const": "overwrite" },
              "path": { "$ref": "#/$defs/path" },
              "content": { "type": "string" }
            }
          },
          {
            "type": "object",
            "additionalProperties": false,
            "required": ["op", "path", "search", "replace"],
            "properties": {
              "op": { "const": "replace" },
              "path": { "$ref": "#/$defs/path" },
              "search": { "type": "string", "minLength": 1 },
              "replace": { "type": "string" }
            }
          },
          {
            "type": "object",
            "additionalProperties": false,
            "required": ["op", "path"],
            "properties": {
              "op": { "const": "delete" },
              "path": { "$ref": "#/$defs/path" }
            }
          }
        ]
      }
    }
  },
  "$defs": {
    "path": {
      "type": "string",
      "minLength": 1,
      "pattern": "^(?!/)(?!.*(?:^|/)(?:\\.{1,2}|[.][gG][iI][tT])(?:/|$))(?!.*//)(?!.*\\/$)(?!.*:)[^\\\\\\u0000]+$"
    }
  }
}
```

2. `create` 要求目标不存在；`overwrite` 要求目标已存在；二者的 `content` 均为完整文件内容。`replace` 要求 `search` 在当前文件中恰好匹配一次，以 `replace` 字符串替换；空替换字符串表示删除该匹配文本。`delete` 要求目标已存在。
3. 响应必须是单个完整 JSON 值；拒绝 Markdown 围栏、前置说明、尾随文本、重复键、非法 JSON 常量、缺字段、未知字段及空 `operations`。合法 JSON 空白不视为尾随文本。
4. 路径按相对 POSIX 路径解释，解析根为隔离 worktree 根目录；拒绝绝对路径、盘符/反斜杠路径、空或重复分隔段、`.`、`..` 及任意大小写形式的 `.git` 路径段。
5. 路径检查必须拒绝目标路径任一现存组成部分（含父目录或目标本身）为符号链接，并验证规范化后的路径仍位于 worktree 根目录内；不得跟随符号链接逃逸。
6. 写入前，对路径逐段检查并在写盘前复核；不能安全拒绝符号链接或保证根目录约束的平台须失败关闭。隔离 worktree 中的并发修改不受支持。
7. 对依赖锚点的编辑，匹配数必须恰为一次；零次或多次均拒绝，不得自动选首个匹配或部分执行。
8. 写盘前将受影响文件复制到内存副本，按操作顺序完成整批 schema、路径、操作校验及模拟；任一项失败，整批不得开始写盘。
9. 同一文件的多个操作按契约顺序在内存副本上依次模拟；每项后续操作以先前模拟结果为输入。
10. 单文件提交使用临时文件与原子替换；只承诺单文件替换语义，不承诺跨平台持久化或多文件事务原子性。
11. 多文件写入中途失败时，报告已提交与未提交文件并保留诊断；不得虚报整批回滚。后续重试不得假设已提交文件自动恢复。

## 决策五：真实 cascade CLI、测试门禁与诊断回传

1. `runner.py cascade` 是级联任务真实编排入口，须实际连接 `phase1_core`、`phase2_parsers`、`phase2_cascade` 与前置扫描仪。
2. 单元测试通过或内部函数可调用，不能代替真实 CLI 闭环验收；CLI 测试须覆盖参数解析、组件接线、上下文构造、编辑交付及状态回传。
3. 仅当预期测试实际运行且退出码为 `0`，对应测试项才判定通过；未执行、仅生成命令、仅解析到测试文件或未取得退出码均不得记为通过。
4. 捕获或重定向 stdout/stderr 的测试边界，须在失败时把捕获输出及 traceback 写入 Runner 可收集的位置。
5. Runner 保存完整运行日志，并向下一轮传递有界诊断摘要；摘要关联失败阶段、退出码与日志位置，不替代完整日志。
6. `SUCCESS` 必须关联实际执行的预期测试记录；补丁可应用不等于代码完整，未运行测试不等于通过。

## 决策六：外挂主控的行为边界

1. 三套外挂主控只负责任务分配、调度及固定格式汇总；这是行为软约束，不是经宿主权限隔离证明的技术强制边界。
2. 汇总须包含来源、状态、产物路径、测试记录及未解决分歧；保留工作者原文，不得包装为主控背书。
3. 主控不得解释或裁定工作者方案、编写产品代码、运行测试或 Debug；这些工作须分配给相应工作者或确定性 Runner。
4. 宿主权限隔离通过验证前，不得声称主控在技术上无法写仓库、执行命令或绕过 Runner。

## 实施阶段映射、TU 范围与验收

| ADR 实施阶段 | `TU-20261215` 阶段 | 对应交付与范围 |
|---|---|---|
| ADR 阶段 1：编辑契约与基线 | Phase 1 | 契约、基线相关单元门禁；具体测试项以 TU 原文为准。 |
| ADR 阶段 2：扫描基础能力 | Phase 2 | 扫描基础单元门禁；不等同于已接入真实 CLI。 |
| ADR 阶段 3：编辑执行器 | Phase 3 | 编辑校验与执行单元门禁；不等同于端到端交付。 |
| ADR 阶段 4：Runner 组件门禁 | Phase 4 | Runner 组件单元门禁；不等同于 cascade 闭环。 |
| ADR 阶段 5：上下文构造器 | Phase 5 | 实现确定性上下文包、必需内容规则、预算处理及审计清单。 |
| ADR 阶段 6：Runner 闭环 | Phase 6 | 将构造器接入真实 `runner.py cascade`，验收编辑交付、测试门禁、日志与状态回传。 |

- 上表建立 ADR 阶段与 TU Phase 1–6 的显式一一映射；Phase 1–4 的既有细项以 TU 原文为准，本 ADR 不臆造其测试明细。
- **`TU-20261215` 仅覆盖 P0 闭环：Phase 5 上下文构造器 + Phase 6 `runner.py cascade` CLI 完整闭环。** Phase 1–4 是前置组件/单测门禁，不构成该 P0 闭环已完成的证据。
- TU 范围内的“完整闭环”仅指上述 P0 交付，不代表本 ADR 全部范围、双宿主兼容性或发布验收完成。
- **P1（固定任务集测量并据结果评估是否引入优化器）明确在 TU 范围外**，是后续演进项；未完成测量与决策记录前，不得宣称已评估优化器。
- 阶段通过只代表该阶段实际执行的检查通过；不得自动推出端到端成功、完整 CI 通过或可发布。

## 取舍与待验证事项

- 固定优先级便于复现和审计，但可能遗漏语义关联；是否优化须由 P1 固定任务集测量决定，不宣称无损。
- 64 KiB 默认预算及 96 KiB 硬上限是待验证的设计边界，不代表已有实现配置、网关 Token 限额或经基准证明的最优值。
- 多文件写入可能部分提交；调用方必须读取文件级状态并制定恢复策略。
- 现有材料不足以确认 `phase2_cascade`、读取器调用点、真实配置或完整操作实现是否兼容；TU 闭环须由源码审计及真实 CLI 测试证据验收。
- 若需归因既有失败，还需该次运行的原始响应、补丁、应用与测试日志、退出码及状态文件；现有材料不足以证明失败原因。