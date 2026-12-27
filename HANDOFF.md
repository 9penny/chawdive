# 接手 ChawDive

ChawDive 是 Windows 中文桌面助手的早期原型。当前目标是让用户能在同一个窗口里提问、改口、停止和确认一个动作。代码以仓库为准。安装目录由源码生成，修改副本不会回写仓库。

## 从哪里开始

| 要做的事 | 阅读入口 | 优先验证 |
|---|---|---|
| 跑起项目 | [README](README.md)、`setup.ps1`、`launch.py` | 文字练习无需模型。先跑 `--ui-check` |
| 修改操作逻辑 | [架构](docs/architecture.md)、`core.py`、`desktop.py` | 过期请求、重复确认、改口、窗口或控件变动 |
| 处理听写与抢话 | [双工](docs/duplex.md)、`voice.py`、`speaker.py` | `--duplex-check` 使用合成音频。真人和硬件验证另记 |
| 改看屏追问和语音输出 | [边看边聊](docs/watch-chat.md)、`conversation.py`、`neural.py`、`launch.py` | `--ui-check` 离屏，`--chat-check` 用配置的模型核对目标换位 |
| 改持续观察 | `live.py`、`watch.py`、`live_panel.py` | `--live-check`、`--progress-check`。真实模型需单独测 |
| 排查部署和构建 | [开发说明](docs/development.md)、[CI](.github/workflows/ci.yml) | Windows 全新环境、锁文件、界面离屏启动 |

表内未带目录的 Python 文件位于 `app/`。版本沿革见 Git 历史。当前自动化结果以 [Actions](https://github.com/9penny/chawdive/actions/workflows/ci.yml) 对应提交为准。

## 已有证据和待验收项

- 合成图、音频及练习窗口的历史结果见 [设计记录](docs/design.md)。这些数字不能当作日常任务成功率。
- 模拟回声下能打断朗读并继续听下一句。外放声压、声道、设备缓冲和真人插话仍需实机验证。没有足够的回声输入时不能判断消除效果。
- 画面变化去重和停止观察已有本地测试。真实模型复测通过一次练习进度变化与合成图片目标换位。繁忙时首段回复可能超过一分钟，仍需做多轮负载和真人实测。
- 当前执行边界是单窗口、单次控件确认。滚动、键盘输入、跨应用编排和无人值守都不在现有验证范围。

下一步按 [ROADMAP](ROADMAP.md) 选择一个场景。交接时更新发生变化的行为、证据和未解决问题，不把临时日志或某台电脑的绝对路径复制到公开仓。
