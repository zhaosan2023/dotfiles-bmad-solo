---
name: multi-model-adversarial-review
description: >-
  Run an explicitly requested online 3-round multi-model adversarial reasoning
  and convergence workflow (Claude Sonnet 5.5 Rev 1 -> GPT-6.2 Astra Rev 2 ->
  Claude Opus 5.5 Rev 3, or a user-specified model sequence) via
  chrome-devtools-remote MCP and an isolated headless Chromium daemon on
  127.0.0.1:9222 using studioglobal.ai. This workflow does not provide live web
  retrieval unless that capability is explicitly added. Use for online
  multi-model adversarial review or 3-model convergence, not as a local repo
  audit or coding/debugging runner.
---

# Multi-Model Adversarial Review (Headless Chromium + StudioGlobal)

## Scope, Routing & Data Boundary

- **仅用户显式指定 `mcp-devtool` 时触发**本工作流（online 3-round adversarial reasoning and convergence review）。It does not promise live web retrieval; the prescribed conversation style is **创意** (reasoning without web search).
- **深度研究与事实核查优先路由至本地网关上网外挂**：深度研究路由至 `veryfd-academic-research`，事实核查/联网审计路由至 `veryfd-factcheck`。For a local repository audit, route to `veryfd-local-subagents`. For complex coding or root-cause debugging, route to `veryfd-ralphloop-multicodedebug`.
- If intent is mixed or ambiguous, clarify the requested scope and obtain the user's decision before sending local material to an external service. Ask the user to review and redact sensitive content before submission.
- These are behavioral constraints, not technical isolation: prompts and submitted content are sent to StudioGlobal, and this workflow does not technically prevent disclosure.

## Prerequisites & Runtime Boundary

1. **Check the MCP listener first** with `chrome-devtools-remote.list_pages`.
2. Before reusing a listener on `127.0.0.1:9222`, verify its process ownership and command line identify this workflow's dedicated `user-data-dir` below. If ownership is unknown or does not match, do not attach to, kill, or replace it; stop and ask the user.
3. The dedicated `user-data-dir` is persistent across daemon restarts and may contain session data. Reuse it only when its ownership is verified and authorized. Do not clear or delete it during teardown; remove it only with explicit user authorization.
4. If `127.0.0.1:9222` returns `ECONNREFUSED` and the session has terminal authorization (e.g., `/bmad-solo` or an explicit user request to run browser multi-model review), start an isolated headless Chromium daemon with `IsDaemon: true`:
   ```bash
   mkdir -p /home/veryfd/snap/chromium/common/aurora-mcp-9222 && exec /snap/bin/chromium --headless --no-first-run --no-default-browser-check --disable-dev-shm-usage --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 --user-data-dir=/home/veryfd/snap/chromium/common/aurora-mcp-9222 --noerrdialogs --ozone-platform=headless --ozone-override-screen-size=1280,900 --use-angle=swiftshader-webgl about:blank < /dev/null
   ```
   Record the returned background `TaskId` for mandatory cleanup. Never edit MCP configuration during installation or workflow setup, set up port forwarding, or kill/hijack a Chromium instance on another port (e.g., `9223`).
5. If strictly inside read-only `/ana-solo` with terminal usage disallowed, stop and ask the user to authorize `/bmad-solo` or start the `9222` instance.

## 3-Round Convergence Procedure

Run each round in its own isolated browser context so history never leaks across models:

| Round | Default Model | Role |
| :--- | :--- | :--- |
| **Rev 1** | `Claude Sonnet 5.5` | Independent first-pass root-cause analysis and proposal |
| **Rev 2** | `GPT-6.2 Astra` | Adversarial stress-test: counterfactuals, hidden assumptions, over-engineering checks |
| **Rev 3** | `Claude Opus 5.5` | Final tie-breaking arbitration and prioritized action plan (`P0`/`P1`/`P2`) |

For each round:

1. Open an isolated page via `chrome-devtools-remote.new_page`:
   - `url`: `https://www.studioglobal.ai/zh-cn`
   - `isolatedContext`: `<short-topic>-rev<1|2|3>-<model>`
2. Take a snapshot (`take_snapshot`):
   - Click the model dropdown in the header and select the round's model.
   - Click `快速搜索` to open settings, switch conversation style to **创意** (pure reasoning, no web search), and set reasoning level to **高**.
   - Focus the main prompt textarea.
3. Inject and submit the prompt via `evaluate_script` using the native `HTMLTextAreaElement.prototype.value` setter, an `input` event, and the submit button click (fallback: `Enter` keydown).
   - **Neutral framing rule:** Provide raw empirical evidence neutrally; do not pre-steer Rev 2 or Rev 3 away from challenging existing ADRs, gateways, or rules.
4. Wait without polling loops: call `schedule(DurationSeconds=25..35)` and end the turn. On wakeup, check completion via `evaluate_script` (`!document.querySelector('button[aria-label*="Stop"], button[aria-label*="停止"]')`) and extract `document.querySelector('main')?.innerText`. If still generating, schedule one more 30–35s wait.

## Mandatory Teardown

Immediately after Rev 3 completes (or on abort), terminate the temporary headless Chromium daemon started for this run with `manage_task(Action="kill", TaskId="<recorded-daemon-task-id>")`. Do not kill a pre-existing instance that was merely verified and reused. Verify no orphan task from this run remains before delivering the synthesized conclusion. The persistent `user-data-dir` is not removed by this cleanup.

## Final Delivery and Host Controller Boundary

- After Rev 3 completes, the host must only faithfully summarize the three rounds' explicit conclusions, disagreements, Rev 3's stated verdict, and limits, with attribution to the relevant round/model and preserving the workers' original wording. Do not add the host's own verdict, explanation, reasoning, or recommendations. Use only these five summary fields: source, status, artifact path, test record, unresolved disagreements; report applicable conclusions, verdict, and limits within those fields without adding fields.
- The host controller is limited to task assignment, scheduling, and that fixed-format summary. It must not participate in explaining or reasoning through proposals or adjudicating them; write or modify product code, change tests, run ad hoc tests, or independently debug or locate root causes.
- If the workflow fails, stop and report the failure truthfully; leave retry to the user or a designated worker. Never exceed the host role to rescue the run.
- These are behavioral soft constraints, not technical isolation. Do not claim hard isolation unless it has been tested on the specific host.
