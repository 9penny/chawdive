# 本地开发与验证

从 Windows 项目目录运行 `setup.ps1` 后，`ChawDive.cmd` 会通过 `launch.py` 启动界面。新窗口默认不共享桌面、不启用麦克风。选定应用后，`app/desktop.py` 负责控件查询和可选的窗口抓图。`app/core.py` 保存短期目标并使旧任务失效。

## 测试入口

```powershell
$env:PYTHONPATH = "app"
.\env\Scripts\python.exe -m unittest discover -s tests
.\ChawDive.cmd --ui-check
.\ChawDive.cmd --check
.\ChawDive.cmd --integration
```

| 命令 | 实际行为 |
|---|---|
| `--ui-check` | 离屏 Qt 状态检查。输入和窗口为模拟对象。 |
| `--check` | 创建独立的屏幕外测试窗口并验证 UIA 回调。若已配置视觉模型，还会用仓库里的 14 条合成任务请求该模型。 |
| `--integration` | 显示练习窗口，预演中止和重新定位，并在练习进程中确认调用“保存”。启用视觉时会先发送练习窗口截图。 |
| `--voice-check` | 使用本地 WAV 回放，不开麦。设置 `CHAWDIVE_AUDIO_FIXTURES` 指向包含 `voice0.wav`、`voice1.wav`、`voice2.wav` 的文件夹。依次录入“请点击保存按钮”“打开计算器”“先停一下，不要发送”，均使用 16 kHz 单声道有符号 16 位 PCM。 |

模型测试可能产生 API 费用。未配置视觉时，本地 UIA 检查仍可运行。核心单元测试也可以直接在 Linux 上运行 `PYTHONPATH=app python3 -m unittest discover -s tests`。

## 可选的 WSL 工作流

如果源码和推理服务凭据位于 WSL，可在 WSL 中创建 `~/.config/chawdive/vision.json`，仅允许本人读取。例如以下配置适用于本机需要认证的服务。

```json
{
  "base_url": "http://127.0.0.1:8000/v1",
  "model": "your-vision-model",
  "api_key_file": "~/.config/chawdive/api-key"
}
```

在 WSL 的项目根目录运行 `python3 launch.py --setup` 把运行副本和启动器安装到 Windows 的 `%LOCALAPPDATA%\ChawDive`。前提是 Windows 已装 uv 或 Python 3.12。后续在 WSL 运行 `python3 launch.py --deploy` 更新副本。该操作会覆盖此目录中同名的项目文件，开发请修改 WSL 源码。也可用 `CHAWDIVE_WINDOWS_DIR` 指定 Windows 目录对应的 WSL 路径。

部署时生成的 `wsl.json` 存放发行版、用户和源码路径，不能分享或提交。Windows 副本通过 WSL 执行模型请求，模型密钥留在 WSL。更换 WSL 视觉配置后重新部署。直接在 Windows 设置 `CHAWDIVE_BASE_URL` 和 `CHAWDIVE_MODEL` 会优先使用 Windows 配置。
