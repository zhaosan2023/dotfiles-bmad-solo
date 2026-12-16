---
name: veryfd-ralphloop-multicodedebug
description: "Vibe-触发的 Ralph Loop：用于复杂多步骤编码或深层根因 Debug，且需要多模型迭代并以 exit 0 为门禁的任务。简单问答、小改、纯三模型评审、未知网页 DOM 调试不触发。"
---

# VeryFD Ralph Loop Multicode Debug

- 仅用于复杂多步骤编码或深层根因 Debug，需要多模型 Ralph Loop 和严格 `exit 0` 门禁；简单问答、小改、纯三模型评审及未知网页 DOM 调试不触发。
- 与 `veryfd-local-subagents` 共用 `~/.local/share/veryfd-local-subagents/runner.py`，通过 Cline bridge 接入；绝不复制或另造 Runner。多模型 Ralph Loop 必须显式调用 `~/.local/share/veryfd-local-subagents/hosts/cline/bridge.py cascade --mode code|debug --input <file> --artifact-dir <dir> --repo <repo> --test-argv '<json>' [--target-files ...] [--snapshot-dirty] [--models "m1,m2,m3"]`；绝不调用旧版两轮 `runner.py patch`。主控不得手动驱动 M1→M2→M3 状态机。
- 默认级联角色：`M1=gpt-6.2-astra` 生成，`M2=claude-sonnet-5.5` 异质修复，`M3=claude-opus-5.5` 最终汇总/补丁。仅当提示明确给出模型 ID 时覆盖默认值；不猜测别名或 ID。
- 只有所有必需检查均通过，Runner 才可 `exit 0`。任何非 `SUCCESS` 结果都必须停止并升级报告；不得把失败包装成通过。
- Debug 必须依次经过 Red Gate → 冻结复现 → Green Gate：先确认复现能暴露问题，再冻结复现，最后按正式流程验证修复。不得事后改写复现来掩盖失败。
- 主控绝不编辑产品代码或测试，也不运行临时测试来完成非 `SUCCESS` 任务；只允许由正式 Runner 流程执行其规定的工作与检查。验证后任何编辑都会使先前结论失效，须重新验证。
- 主控边界（行为软约束）：主控仅负责任务分配、调度与固定格式汇总。汇总仅列「来源、状态、产物路径、测试记录、未解决分歧」五项，并保留工作者原文。严禁主控参与方案解释、推演或裁决，严禁编写/修改产品代码、改测试、跑临时测试或自行 Debug/定位根因；仅允许正式 Runner 流程执行其规定的工作与检查。失败时如实止步，交由用户或指定工作者重试，绝不越权救场。验证后任何编辑都会使先前结论失效，须重新验证。以上仅为行为软约束；未经具体宿主实测，不得宣称存在硬隔离。报告 Runner 结果、实际检查和未解决限制，不夸大验证结论。