# 从问题到一次确认

```mermaid
flowchart LR
  User[文字或本地听写] --> Panel[Panel]
  Panel --> Session[Session 会话与版本]
  Session --> UIA[当前窗口控件]
  UIA -->|目标明确| Hint[指引或编号]
  UIA -->|需要解释且已配置| Image[单窗口截图]
  Image --> Broker[launch.py 视觉请求]
  Broker -->|说明与点位| Visual[仅视觉标注]
  Hint --> Confirm[用户确认]
  Confirm --> Check[重新核验窗口和控件]
  Check --> Invoke[UIA Invoke]
  Watch[持续观察] --> Image
  Local[本地进度条] --> Panel
```

## 代码如何分工

| 入口 | 负责 | 关键限制 |
|---|---|---|
| [launch.py](../launch.py) | 启动 Windows 子进程，转发模型请求，支持 WSL 部署与 RPC | 视觉请求最多两个并发名额。Windows 和 WSL 配置分开，应用层不保留密钥 |
| [main.py](../app/main.py)、[panel.py](../app/panel.py) | 分派检查模式、窗口选择、消息分发与练习应用 | UI 线程验证版本、窗口和几何信息后才显示结果 |
| [core.py](../app/core.py) | 意图、同名按钮、坐标约束、会话有效期 | 临时字幕不能发起任务。纯视觉回复没有可执行按钮 |
| [desktop.py](../app/desktop.py) | Windows UIA、截图、进度读取和调用 | 只在目标窗口内获取控件。点击前重新查找，失败即拒绝 |
| [voice.py](../app/voice.py)、[speaker.py](../app/speaker.py)、[duplex.py](../app/duplex.py) | 录音、识别、播放、回声参考 | 输入输出与 UI 解耦。详见 [音频流](duplex.md) |
| [watch.py](../app/watch.py)、[live.py](../app/live.py)、[live_panel.py](../app/live_panel.py) | 采样、去重、限流、反馈和本地进度 | 本机进度模式不发图。自动分析只跟进当前观察对象 |
| [tests](../tests)、[app/fixtures](../app/fixtures) | 核心回归、合成图和目标矩形 | Windows 检查另由主入口参数分派。见 [验证范围](development.md) |

## 看屏中的对话

[conversation.py](../app/conversation.py) 只保存已核验的文本问答和上一次自动摘要。每个 Watch 独立持有这些内容。局部字幕和未完成的回答不会进入历史。UIA 选择与点击权限仍由 Session 单独管理。每次请求只带当前一张图。

[launch.py](../launch.py) 为每个请求创建独立子进程，通过私有管道转发可显示的回复片段。取消请求会关闭对应进程，服务端是否立即停止计算取决于模型服务。界面仍按版本、观察实例和窗口边界丢弃迟到的事件。自动观察只显示最终校验结果，手动提问允许先读出完整句子，坐标只在完整结果通过校验后生效。

## 排查顺序

- 旧答案重新出现时，检查 `Session.version`、`Panel.interrupt`、待处理请求和 `Scene.finish`。停止不能撤回已发给操作系统的动作。
- 识别到按钮却不能执行时，先对比应用、进程、控件运行时标识、矩形、遮挡和有效期。不要自动改用鼠标坐标。
- 观察模式没有回答时，确认服务配置、窗口是否改名、画面是否稳定、是否有正在处理的用户问题，以及模型是否超时。
- 输入电平或回声异常时，先检查选中的声道，再用合成回放切分音频处理与物理设备问题。
