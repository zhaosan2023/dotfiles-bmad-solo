---
task_id: TU-20261220-delimited-block-edit-transport
contract_version: "1.0"
title: 实现混合免转义定界块编辑传输协议（Protocol V2）与 JSON 诊断收据
status: READY
related_adr: ADR-20261220-delimited-block-edit-transport
---

# TU-20261220：混合免转义定界块编辑传输协议与 JSON 诊断收据

## 分阶段原子任务边界

- **Phase 1（仅改 `addons/veryfd-local-subagents/cascade_cli.py`）**：
  1. 新增 `format_json_error_receipt(raw_text, exc)`（记录 UTF-8 字节数与 `err.pos` 前后最多 80 字符转义切片）。
  2. 新增 `derive_deterministic_nonce(canonical_text, attempt_index=0, max_salts=16)`（32 字符小写十六进制 SHA-256 确定性 nonce，扫描防碰撞）。
  3. 新增 `parse_hybrid_edit_payload(raw_text, expected_nonce)`（严格校验单行 JSON manifest、拒绝重复键/`NaN`/`Infinity`、按序解析 `<<<BLOCK:<id>:<nonce>>>>` / `<<<END_BLOCK:<id>:<nonce>>>>` + 字面 `EOF`、严格剥离首尾单个结构 LF、还原为 `parse_strict_edit_payload` 同构对象）。
  4. 保持现有 `parse_strict_edit_payload` 兼容，并在 `cascade_cli.py` 的 `model_caller` 中支持混合定界块传输（将 nonce 与传输说明追加在动态用户 prompt 末尾，优先按 `expected_nonce` 解析混合格式，或兼容纯 JSON；解析失败附带诊断收据）。
  5. 门禁：`python3 -m unittest addons/veryfd-local-subagents/tests/test_runner.py` 退出码 `0`。

- **Phase 2（仅改 `addons/veryfd-local-subagents/runner.py`）**：
  1. 在 `_generate_patch` 中复用 `cascade_cli.format_json_error_receipt`（解析失败时将诊断收据写入 `failure_receipt`），并支持与 `cascade_cli` 一致的混合免转义定界块解析。
  2. 门禁：`python3 -m unittest addons/veryfd-local-subagents/tests/test_runner.py` 退出码 `0`。

- **Phase 3（仅改 `addons/veryfd-local-subagents/tests/test_runner.py`）**：
  1. 覆盖 `format_json_error_receipt`（字节数与 `err.pos` 切片）。
  2. 覆盖 `derive_deterministic_nonce`（确定性、碰撞递增 salt 与耗尽报错）。
  3. 覆盖 `parse_hybrid_edit_payload`：含 Mermaid 双引号/反引号的 Markdown、`replace` 首尾带/不带空行、空块、正文 CRLF 保留、拒绝重复 JSON 键/尾随垃圾/缺块/错序/未知引用/结构行 CRLF/失败关闭。
  4. 门禁：`python3 -m unittest addons/veryfd-local-subagents/tests/test_runner.py` 退出码 `0`。
