# Multi-Model Adversarial Review

此 addon 提供 Gemini 宿主的三轮在线多模型对抗推理与收敛流程：通过 `chrome-devtools-remote` MCP，在 StudioGlobal 上分别进行独立分析、对抗检验和最终仲裁。它面向明确要求的在线评审，不等同于本地仓库审计或代码执行工具。

## 安装与路由

- 初始仅支持 Gemini 宿主。
- 必须显式 opt-in：使用 `--include-online-review` 才包含此 addon；默认不安装，且不得加入 `CORE_SOURCES`。
- 浏览器/MCP 在线评审使用独立于本地 runner 的运行时。仓库审计走 `veryfd-local-subagents`；复杂编码或根因调试走 `veryfd-ralphloop-multicodedebug`。混合或含糊的请求须先澄清，不能默认把本地材料发往外部服务。

## 运行与隐私边界

- 当前技能依赖机器特定路径：`/home/veryfd/snap/chromium/common/aurora-mcp-9222` 和 `/snap/bin/chromium`，以及 `127.0.0.1:9222` 上可用的 `chrome-devtools-remote` MCP。不要因安装此 addon 修改 MCP 配置。
- 提交前请用户审查并删去敏感内容。此要求是行为约束，不是技术隔离；提交内容会发送至外部 StudioGlobal 服务。
- 专用 `user-data-dir` 会跨 daemon 重启保留，可能含会话数据。复用前须核实 9222 监听进程属于此运行时；无法确认所有权时停止，不要接管或终止。清理 daemon 不会清除该目录。

## 已知限制

- 工作流提供三轮推理与综合，不承诺实时网页检索；除非另行明确添加该能力。
- 需要用户授权的终端运行条件、Chromium、MCP 和网络访问；路径及服务可用性依赖目标机器环境。
- 三轮上下文虽使用独立浏览器上下文，但这不构成对外部服务的数据隔离或隐私保证。
