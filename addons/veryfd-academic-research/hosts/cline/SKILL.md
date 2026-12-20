---
name: veryfd-academic-research
description: "(外挂)路由多(单)模型上网深度研究/分析/academic：当用户明确要求联网深度研究、学术研究、理论分析、论文支撑或文献综述时触发。复用本地自定义网关 runner.py 的 :academic 变体；不访问本地仓库文件，不替代本地代码审查。"
---

# VeryFD Academic Research (Cline)

- **触发边界**：仅在用户明确要求联网深度研究、学术研究、理论/论文支撑或文献综述时触发（覆盖 `(外挂)路由多(单)模型上网深度研究/分析/academic`）。普通本地代码审查或工程调试不触发。
- **唯一执行入口**：复用 `~/.local/share/veryfd-local-subagents/runner.py`（或经 `hosts/cline/bridge.py` 转发），不另建执行器。
  - 单模型深度研究：`python3 ~/.local/share/veryfd-local-subagents/runner.py inspect --model <base>:academic --input <scratch-file> --artifact-dir <dir>`
  - 多模型交叉研究：`python3 ~/.local/share/veryfd-local-subagents/runner.py review --models "<m1>:academic,<m2>:academic,<m3>:academic" --input <scratch-file> --artifact-dir <dir>`
- **模型与后缀红线**：模型未指定时先运行 `runner.py models` 获取实时精确 ID；仅允许映射为精确末尾后缀 `<base>:academic`，严禁剥除 `:academic` 后缀或静默降级为基础模型。
- **不访问本地文件与数据安全**：严禁读取本地仓库文件来补充 prompt，严禁隐式附带仓库上下文，严禁向网关发送本地路径、环境变量或密钥；仅将用户明确提供的任务内容写入 scratch 供 `runner.py` 读取。
- **主控边界与固定五项汇总格式（行为软约束）**：主控仅负责任务分配、调度与固定五项格式汇总（**来源、状态、产物路径、测试记录、未解决分歧**），并保留工作者原文。严禁主控参与方案推演或裁决；收到非 `SUCCESS` 即停止并如实报告，不得将部分结果或无证据文本表述为已核验通过。
