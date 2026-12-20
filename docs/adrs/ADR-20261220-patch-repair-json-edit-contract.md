---
adr_id: ADR-20261220-patch-repair-json-edit-contract
title: 将 patch 与 repair 接入封闭 JSON 编辑契约
status: PROPOSED
date: 2026-12-20
---

# ADR-20261220：将 patch 与 repair 接入封闭 JSON 编辑契约

## 状态

**PROPOSED**

## 背景

`ADR-20261215` 决策四引入了封闭 JSON 编辑契约：模型返回 `{"summary": ..., "operations": [...]}`，由 `phase1_core.validate_and_apply_operations` 校验并应用操作，再由 `phase1_core.generate_canonical_diff` 生成规范补丁产物。

根据本 ADR 所依据的交叉评审摘要，该契约目前仅接入 `runner.py cascade`（`cascade_cli.py`）。`runner.py` 中的 `patch` / `repair` 路径，包括 `_patch_messages`、`_generate_patch` 和 `_verify_patch`，仍要求模型生成 raw unified diff，并使用 `git apply --check` / `git apply` 处理模型输出。

这使 `patch`、`repair` 及 `--auto-repair` 轮次依赖模型手写补丁格式。在修改大段代码或 Markdown 文档时，该路径会反复遇到 `git apply --check failed: error: corrupt patch`。同时，`cascade` 与 `patch` / `repair` 使用不同的模型写盘协议，形成行为分叉和回归风险。

## 决策

### 1. 统一 `patch` / `repair` 的模型编辑协议

保留 `patch` 和 `repair` 命令及其既有命令语义，但将其模型编辑输入改为复用现有封闭 JSON 编辑契约：

1. 使用 `cascade_cli.parse_strict_edit_payload` 严格解析模型输出。
2. 使用 `phase1_core.validate_and_apply_operations` 校验并应用编辑操作。
3. 使用 `phase1_core.generate_canonical_diff` 生成规范补丁产物。

实现应复用现有接口，不另行定义一套模型输出协议或重复实现解析、校验和规范 diff 生成逻辑。

### 2. 禁止将模型手写 unified diff 作为应用输入

`patch`、`repair` 及自动修复路径不得再要求模型输出 raw unified diff，也不得将模型原始输出直接交给 `git apply --check` 或 `git apply`。

模型输出只能作为待严格解析的 JSON 编辑载荷。文件修改应由本地封闭操作契约确定性地校验和应用；`patch_gen<n>.diff`、`verified.diff` 等补丁产物应由本地规范 diff 生成流程产生，而不是由模型手写后直接应用。

### 3. 覆盖每一轮自动修复与 repair

上述协议适用于 `repair` 的每一轮以及 `--auto-repair` 的每一轮。遇到无效 JSON、非法操作或校验失败时：

- 生成结构化 `failure_receipt`；
- 不将原始模型输出回退到 raw unified diff 路径；
- 保留现有的 `MISSING_CONTEXT:` 协议；
- 对重试或终止的处理遵循既有轮次控制语义。

### 4. 全局验收原则

任何活跃的模型写盘入口——`cascade`、`patch`、`repair`——均不得把模型手写 unified diff 当作应用输入。

## 不可妥协红线

1. 不将 raw unified diff 作为 `patch`、`repair` 或自动修复轮次的模型输出契约。
2. 不将模型原始输出直接传给 `git apply --check` 或 `git apply`。
3. 不因 JSON 解析失败、操作非法或校验失败而回退到模型手写 diff 路径。
4. 不绕过 `parse_strict_edit_payload`、`validate_and_apply_operations` 或 `generate_canonical_diff` 所代表的现有封闭编辑流程。
5. 每一轮失败都必须生成结构化 `failure_receipt`，并继续遵守 `MISSING_CONTEXT:` 协议。
6. 命令名称和既有 `patch` / `repair` 命令语义在本决策中保持不变。
7. 未经单独决策，不扩大本变更为修改 `cascade_cli.py`、`phase1_core` 或变更 JSON 操作协议。

## 影响范围

- `addons/veryfd-local-subagents/runner.py`：调整 `patch` / `repair` 及自动修复路径，使其复用封闭 JSON 编辑契约。
- `addons/veryfd-local-subagents/tests/test_runner.py`：补充 `patch` / `repair` JSON 契约、raw unified diff 拒绝及自动修复轮次校验测试。
- Gemini / Cline 宿主：通过 `scripts/dispatch_addons.sh` 同步本决策对应的实现。
