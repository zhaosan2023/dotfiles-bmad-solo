---
adr_id: ADR-20261220-delimited-block-edit-transport
title: 混合免转义定界块编辑传输协议（Protocol V2）与 JSON 异常诊断收据
status: PROPOSED
date: 2026-12-20
---

# ADR-20261220：混合免转义定界块编辑传输协议（Protocol V2）与 JSON 异常诊断收据

## 状态

**PROPOSED**

## 背景

`ADR-20261215` 与 `ADR-20261220-patch-repair-json-edit-contract` 已将 `cascade`、`patch`、`repair` 统一至封闭 JSON 编辑契约，彻底消除了大模型手写 unified diff 导致的 `git apply --check failed: corrupt patch`。但在编辑大段代码或含 Mermaid 双引号/反引号的 Markdown 正文时，将长正文塞入严格 JSON 字符串字面量仍存在结构性转义脆弱性（易触发 `Expecting ',' delimiter`）。

## 决策

### 1. 短期止血（C）：JSON 解析异常诊断收据
在 `cascade_cli.py` 新增 `format_json_error_receipt(raw_text, exc)`：
- 记录实际交给 JSON 解析器的文本 UTF-8 字节数（严格 UTF-8 编码，不可编码时显式标注）。
- 记录 `err.pos`（字符索引）前后各最多 80 个字符的原文切片，并对控制字符进行安全转义（`repr` / 脱敏）。
- 解析失败时 fail-closed，绝不进行启发式修复后写盘。

### 2. 长期升级（B）：混合免转义定界块纯传输适配层
采用“单行紧凑 JSON manifest + 免转义定界块 + 字面 `EOF`”双段格式，作为**纯传输适配层**还原为 `parse_strict_edit_payload` 同构对象，再进入现有 `phase1_core.validate_and_apply_operations` 与 `generate_canonical_diff`：

```text
<单行紧凑 UTF-8 JSON manifest>\n
<<<BLOCK:<id>:<nonce>>>>\n
<content>
\n<<<END_BLOCK:<id>:<nonce>>>>\n
...
EOF
```

- **Nonce 派生**：`derive_deterministic_nonce(canonical_text, attempt_index=0, max_salts=16)`，取 `SHA256(b"veryfd-edit-v2\0" + canonical_text.encode("utf-8") + b"\0" + str(attempt_index).encode() + b"\0" + str(salt).encode()).hexdigest()[:32]`（16 字节 = 128 bit = 32 个小写十六进制字符）；扫描请求输入防碰撞，碰撞则递增 `salt` 至上限；置于 prompt 末尾动态区不破坏静态前缀缓存。
- **Manifest 严格校验**：顶层仅允许 `summary`（`str`）与 `operations`（非空 `list`）；拒绝重复键、`NaN`/`Infinity` 与额外字段。`create`/`overwrite` 允许 `content` 或 `content_ref`（二选一）；`replace` 的 `search`/`replace` 各自允许内联或 `search_ref`/`replace_ref`（二选一）；`delete` 不允许引用字段。
- **定界块与换行契约**：
  - 块 ID 限定 `[A-Za-z0-9_-]{1,32}` 且唯一，按 manifest 中引用首次出现顺序排列。
  - 结构分隔符严格为 LF（`\n`），结构行含 `\r\n` 一律拒绝；正文内部保留原始 `\r`/`\r\n`/空行，禁止 `strip()` 或换行标准化。
  - 解码仅剥离起始标记行后的 1 个结构 LF 与结束标记行前的 1 个结构 LF；空块为两个结构 LF 相邻；不引入冗余 `trailing_newline` 字段，不引入行级转义（byte-stuffing）。
  - 末尾必须以字面 `EOF` 行结束（允许末尾单个可选 LF），拒绝任何尾随文本。
- **Fail-Closed**：缺块、重复/未引用块、重复/未知引用、块错序、尾随文本、非法 JSON 一律抛出 `ValueError`，绝不触碰写盘；纯 JSON 模式由宿主显式选择，不把失败的混合响应猜测为 JSON。

## 不可妥协红线

1. 不引入正文行级转义（byte-stuffing）。
2. 不绕过 `phase1_core.validate_and_apply_operations` 与 `generate_canonical_diff`。
3. 任何解析/引用校验失败必须在写盘前拦截。
4. 不破坏现有纯 JSON `parse_strict_edit_payload` 向后兼容性。
