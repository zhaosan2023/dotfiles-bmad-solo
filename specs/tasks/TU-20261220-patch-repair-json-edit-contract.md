---
task_id: TU-20261220-patch-repair-json-edit-contract
contract_version: "1.0"
title: 将 patch 与 repair 接入封闭 JSON 编辑契约
status: READY
related_adr: ADR-20261220-patch-repair-json-edit-contract
---

# TU-20261220：将 patch 与 repair 接入封闭 JSON 编辑契约

## 任务目标

保留 `patch` / `repair` 命令语义，将 `runner.py` 中相关模型写盘路径统一接入现有封闭 JSON 编辑契约，并为该契约补充回归测试。

## 范围与约束

- Phase A：仅 `addons/veryfd-local-subagents/runner.py`
- Phase B：仅 `addons/veryfd-local-subagents/tests/test_runner.py`
- 不修改 `cascade_cli.py` 或 `phase1_core.py`。

## Phase A：仅修改 `runner.py`

1. 调整 `_patch_messages`，要求模型返回单个纯 JSON 对象（`{"summary": ..., "operations": [...]}`，允许 `create`/`overwrite`/`replace`/`delete`），不再要求 raw unified diff；保留 `MISSING_CONTEXT:` 协议。
2. 调整 `_generate_patch` / `_verify_patch`，复用 `cascade_cli.parse_strict_edit_payload`、`phase1_core.validate_and_apply_operations` 和 `phase1_core.generate_canonical_diff` 在隔离 worktree 中确定性写盘并由本地 `git diff` 生成 `patch_gen<n>.diff` / `verified.diff`。
3. 禁止将模型原始输出传给 `git apply --check` 或 `git apply`；无效 JSON、非法操作或校验失败时写入 `failure_receipt` 并停止/进入下一轮自动修复，绝不回退到 raw unified diff。
4. 门禁：`python3 -m unittest addons/veryfd-local-subagents/tests/test_runner.py` 退出码 `0`。

## Phase B：仅修改 `test_runner.py`

1. 覆盖 JSON 正常写盘并生成规范 diff。
2. 覆盖拒绝 raw unified diff（不传入 `git apply`，生成 `failure_receipt`）。
3. 覆盖 `repair` 与 `--auto-repair` 轮次校验及 `MISSING_CONTEXT:` 协议保留。
4. 门禁：`python3 -m unittest addons/veryfd-local-subagents/tests/test_runner.py` 退出码 `0`。
