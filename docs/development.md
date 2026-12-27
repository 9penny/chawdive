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
| `--integration` | 显示练习窗口，预演中止和重新定位，在练习进程中确认调用“保存”，再从右侧“查看”改选左侧并核对回调。启用视觉时会先发送练习窗口截图。 |
| `--voice-check` | 使用本地 WAV 回放，不开麦。设置 `CHAWDIVE_AUDIO_FIXTURES` 指向包含 `voice0.wav`、`voice1.wav`、`voice2.wav` 的文件夹。依次录入“请点击保存按钮”“打开计算器”“先停一下，不要发送”，均使用 16 kHz 单声道有符号 16 位 PCM。 |

### 实时交互检查

| 命令行参数 | 检查范围 |
|---|---|
| `--chat-check` | 通过配置的视觉模型连续发送两张内置图片，换位后用“它”追问并核对落点。打印首段和完整答复耗时，不接触桌面或音频设备。可能产生模型费用 |
| `--duplex-check` | 本地合成一段朗读和两句用户语音，模拟延迟回声、重叠插话及打断后的下一句。需要中文 SAPI 语音和本地识别模型。音频设备由测试替代，无需联网或另备录音 |
| `--realtime-check` | 使用 `--voice-check` 的三段 WAV，按原速输入 32 毫秒音频块，记录检测到开口、临时字幕和整句转写的时间。不开麦 |
| `--progress-check` | 自动打开练习窗口，读出 20% 和 80%，检查停止跟踪，不调用模型 |
| `--live-check` | 使用真实的练习窗口画面和模拟模型回复。验证静止时不重复请求、动画结束后跟进一次、停止后不再请求 |
| `--live-model-check` | 将上述合成练习窗口的真实截图发送到已配置的视觉服务，要求模型分别读出 20% 和 80%。需要可用的模型，可能计费 |

这些参数都传给 `ChawDive.cmd`。普通看屏需要手动选择窗口并确认，自动检查只绑定自身启动的练习进程。仅运行核心测试也需要安装 Pillow 和 NumPy。

### 重名按钮的语音回放

设置 `CHAWDIVE_AUDIO_FIXTURES` 为包含 `choice0.wav` 到 `choice7.wav` 的目录，音频格式同上。按顺序准备“查看按钮在哪”“右边那个”“第二个”“帮我点”“不对，换左边的”“第一个”“帮我点”“先停一下”，然后运行 `ChawDive.cmd --choice-voice-check`。

此检查使用真实 VAD、SenseVoice 和离屏浮窗，窗口控件和执行器为模拟对象。允许方位词未识别时重新询问编号，但不允许选错、跳过确认或停止后留下待执行动作。检查输出记录了方位词被识别还是回退到询问编号。它不能替代真人语音和应用操作测试。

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

## 依赖与持续集成

`requirements.txt` 描述直接依赖，`requirements-windows.lock` 保存 Windows x64、Python 3.12 实际安装的完整版本及可接受的包哈希。安装器只接受带匹配哈希的二进制分发。更新依赖时，在 Windows 项目根目录用 uv 重新解析并审查差异。

```powershell
uv pip compile requirements.txt --python-version 3.12 --python-platform windows --generate-hashes --no-build --no-annotate --no-header -o requirements-windows.lock
.\setup.ps1
uv pip check --python env\Scripts\python.exe
.\ChawDive.cmd --ui-check
```

`setup.ps1 -UsePip` 使用 PATH 上的 Python 3.12 和标准 venv，适合 CI 或没有 uv 的环境。更新 NumPy 或 Pillow 时同时核对 [CI](../.github/workflows/ci.yml) 的 Linux 测试依赖。

```bash
ruff check app tests tools launch.py
ruff format --check app tests tools launch.py
PYTHONPATH=app python3 -m unittest discover -s tests -v
```

合并请求、推送 main 和手动运行都会触发 CI。Linux 检查 Ruff 和核心测试。Windows 新建环境并校验依赖、单测和离屏 Qt 交互。两者都不下载语音模型、不使用设备密钥、不调用外部推理，不发布软件包。涉及真实外放、窗口操作和在线推理的验收单独记录。
