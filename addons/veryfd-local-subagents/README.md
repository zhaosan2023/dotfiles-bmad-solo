# veryfd-local-subagents

这是一个可选的本地子代理外挂：它把本地 runner 与宿主 Skill 接起来，不修改 BMAD 核心，也不要求把该外挂纳入 BMAD 的升级流程。

## 与 V4/V5 的边界

- 外挂与 BMAD V4、V5 的核心实现和版本升级解耦；卸载外挂不卸载或改写 BMAD。
- 部署器只管理自己的 runner、Cline bridge、README、manifest 和所选宿主的 Skill 文件。
- 不改写 Cline rules、BMAD V5 路由规则、BMAD Suite 插件目录、Cline MCP settings，也不读写用户配置文件。
- 部署器绝不覆写 `~/.config/veryfd-local-subagents/config.json`。密钥不应写入配置文件。

## 配置

配置文件位置为 `~/.config/veryfd-local-subagents/config.json`，权限应为 `0600`。以下是字段示例；具体模型名称和取值应按本地服务及 runner 的要求调整：

```json
{
  "endpoint": "http://127.0.0.1:8000/v1",
  "models": {
    "default": "local-model",
    "review": "local-model"
  },
  "timeouts": {
    "connect_seconds": 10,
    "request_seconds": 120
  },
  "limits": {
    "max_input_tokens": 32768,
    "max_output_tokens": 4096,
    "max_concurrency": 2
  }
}
```

不要在此文件中保存 API key 或其他密钥。需要密钥时，通过环境变量提供：

```sh
export SUBAGENT_API_KEY='your-local-service-key'
```

创建或编辑配置时，请勿覆盖已有文件；确保目录与文件权限合适：

```sh
mkdir -p "$HOME/.config/veryfd-local-subagents"
chmod 700 "$HOME/.config/veryfd-local-subagents"
```

配置文件应由用户自行创建，并设置为 `0600`。

## 部署、体检与卸载

从仓库根目录执行。脚本使用 Python 3.10 标准库；若文件没有可执行权限，可先运行 `chmod +x ./scripts/dispatch_addons.sh`。

```sh
./scripts/dispatch_addons.sh --deploy
./scripts/dispatch_addons.sh --deploy --host cline,gemini
./scripts/dispatch_addons.sh --doctor
./scripts/dispatch_addons.sh --doctor --host cline,gemini
./scripts/dispatch_addons.sh --uninstall
./scripts/dispatch_addons.sh --uninstall --host all
```

`--host` 接受 `cline`、`gemini`、`all` 或逗号分隔的宿主列表，默认是 `cline`。部署会保留先前已登记的宿主；卸载默认移除 Cline Skill，指定 `--host all` 可移除所有已登记宿主及共享核心文件。若受管文件被外部修改，卸载默认拒绝删除；确认后可使用 `--force`。`--force` 也允许部署器替换被修改的受管目标或已有的未登记目标。

可用 `--home-dir` 指定隔离的 HOME，或用 `--source-dir` 指定外挂源目录。例如：

```sh
./scripts/dispatch_addons.sh --deploy --host gemini --home-dir /tmp/addon-home
```

## runner.py 与 bridge.py

部署后的 runner 和 Cline bridge 位于受管核心目录。用 `--help` 查看各自支持的具体参数：

```sh
python3 "$HOME/.local/share/veryfd-local-subagents/runner.py" --help
python3 "$HOME/.local/share/veryfd-local-subagents/hosts/cline/bridge.py" --help
```

Cline bridge 是 Cline 宿主侧的入口；`runner.py` 是本地 runner。两者的参数以各自 `--help` 输出为准。

## 测试

从仓库根目录运行：

```sh
python3 -m unittest discover -s addons/veryfd-local-subagents/tests -v
```
