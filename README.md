# ChawDive

**用中文问一个 Windows 按钮在哪，看它亮起来，再决定要不要点。**

A Windows desktop assistant for Chinese voice and text. Find controls locally, get optional visual guidance, and confirm each action yourself.

![ChawDive 在练习窗口里找到了保存按钮](docs/panel.png)

ChawDive 是一个早期原型。它会在选定窗口里查找按钮。只有一个匹配时用绿色圆环标出位置，遇到同名按钮时显示编号。接着说“帮我点”，再用鼠标按浮窗里的「确认点击」，它就通过 Windows UI Automation 调用按钮。目标不明确时，可选的视觉模型可以看图指路。模型给出的坐标只用于标注。

## 两分钟试用

准备 Windows 11 x64、Git 和 [uv](https://docs.astral.sh/uv/) 或带有 `py` 启动器的 Python 3.12 x64。在 PowerShell 中运行以下命令。

```powershell
git clone https://github.com/9penny/chawdive.git
Set-Location chawdive
.\setup.ps1
.\Practice.cmd
```

安装脚本在仓库内创建独立的 `env` 环境。文字练习无需 WSL、GPU、API 密钥或模型下载。

1. 输入“保存按钮在哪？”观察练习窗口中的绿色圆环。
2. 输入“帮我点”或按浮窗里的同名按钮。这时仍可按「停止」取消。
3. 按「确认点击」。练习窗口会显示“收到点击 · 保存”，不会写入文件。

### 试试中途改口

练习窗口里有两个「查看」按钮。输入“查看在哪？”，再试下面这段对话。

| 你说或输入 | 浮窗的反应 |
|---|---|
| 右边那个 | 高亮右侧的编号。也可以说“第二个”，或直接按浮窗里的数字 |
| 帮我点 | 等待确认，此时还没点击 |
| 不对，换左边的 | 撤销上次确认，改选左边。也可以说“第一个” |
| 帮我点 | 重新显示确认按钮。按下后练习窗口应显示“收到点击 · 左侧查看” |

一次最多标出 9 个同名按钮，编号按按钮上边缘从上到下、同高时从左到右排列。说“另一个”仅适用于已选中两者之一时。上下或左右分不清时请按编号。合成语音测试中有方位词被误听，**确认前请看选中的编号**。

日常使用运行 `.\ChawDive.cmd`，从浮窗选择一个已打开的窗口。可以拖动品牌名移动浮窗。窗口改名、移动或提示超过 30 秒后需要重新定位。

## 可选功能

### 中文语音

在仓库根目录运行 `.\setup.ps1 -Voice`。脚本会从 [sherpa-onnx 的模型发布页](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models)下载约 156 MiB 的 SenseVoice 和 Silero VAD 文件，校验 SHA-256 后安装到 `models`。模型没有随仓库分发，使用前请查阅各自的许可条件。

启动后按「开麦」开始连续听写，按「关麦」结束。音频在本机处理。**停止任务后麦克风仍可继续听写。** 说“先停一下”、按「停止」或快速连按两次 Esc 可取消待执行动作。已经交给应用的操作无法撤回。

### 看图指路

默认不截图。需要看图时，配置一个能接收图片并支持 OpenAI Chat Completions 的服务。下例假设本机已有模型服务，请把模型名换成实际 ID。

```powershell
$env:CHAWDIVE_BASE_URL = "http://127.0.0.1:8000/v1"
$env:CHAWDIVE_MODEL = "your-vision-model"
.\ChawDive.cmd
```

如果服务要求认证，请在当前进程环境中提供 `CHAWDIVE_API_KEY`。也可以在用户主目录下的 `.config/chawdive/vision.json` 设置 `base_url`、`model` 和可选的 `api_key_file`。使用远程服务时请选用可信的 HTTPS 地址。

**隐私边界**　开启视觉后，本机控件查找无法回答时，会把当前问题和所选窗口的截图发送到配置的服务。截图可能包含隐私信息，没有自动脱敏。收到停止指令后，已发出的请求仍可能在服务端计算，旧回复会被忽略。不要在付款、凭据输入或其他敏感窗口中试用。

## 能力和限制

- 目前支持单个窗口中的按名称找按钮、指引、确认后调用和中途取消。没有自动输入、持续录屏、任意命令执行或跨应用任务编排。
- 自绘控件、完全重叠的按钮、被遮挡的窗口等可能无法直接操作。改选或确认时会重新核对同名按钮的身份和位置。控件变化会使旧选择失效，调用后仍需用户核对应用反馈。
- 开发环境为 Windows 11 x64。验证使用独立练习窗口、合成截图和合成语音，尚未验证复杂应用中的长期可靠性或真人全双工语音。

[设计取舍与源码参考](docs/design.md) · [本地开发与测试](docs/development.md) · [合成界面评测记录](docs/visual.csv)

## 许可证

ChawDive 源码采用 [Apache License 2.0](LICENSE)。[NOTICE](NOTICE) 记录版权信息。第三方依赖与模型按各自许可证使用。
