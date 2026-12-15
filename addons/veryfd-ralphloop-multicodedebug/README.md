# VeryFD Ralph Loop Multicode Debug

面向复杂多步骤编码与深层根因 Debug 的 Vibe Skill：使用多模型 Ralph Loop，并以 `exit 0` 作为成功门禁。简单问答、小改、纯三模型评审及未知网页 DOM 调试不触发。

## Runner 与默认级联

本 Skill 与 `veryfd-local-subagents` 共用 `~/.local/share/veryfd-local-subagents/runner.py`，不复制 Runner。宿主主控不得手动驱动 M1→M2→M3 状态机。

默认角色如下；只有用户提示明确指定模型 ID 时才覆盖，不猜测 ID：

- `M1=gpt-6.2-astra`：生成。
- `M2=claude-sonnet-5.5`：异质修复。
- `M3=claude-opus-5.5`：最终汇总与补丁。

`exit 0` 仅表示所有必需检查均通过。Runner 返回非 `SUCCESS` 时必须停止并升级报告，不能包装为通过。

## Debug 门禁与主控边界

Debug 按 Red Gate → 冻结复现 → Green Gate 执行：先确认复现能暴露问题，冻结复现后再验证修复；不得改写复现以掩盖失败。验证后任何编辑都会使先前结论失效，须重新验证。

主控绝不编辑产品代码或测试，不运行临时测试来完成非 `SUCCESS` 任务；只允许正式 Runner 流程执行规定的工作与检查。Skill 是行为约束，不是宿主层面的技术写入隔离。报告实际 Runner 结果、检查状态与限制，不夸大结论。