# ChawDive 首版设计与验证

首版聚焦 Windows 上的中文指引、跟进和确认执行。下文记录设计来源和当前验证范围。

[OpenAI 的用法说明](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)和[产品演示](https://openai.com/index/meet-skydive/)里，最值得先验证的场景是从“教我”过渡到“替我做”。用户在同一任务中可以切换说话和打字，也可以中途纠正。首版把这个场景压缩到一个按钮，先验证指引、上下文和接管。

## 八个项目的源码决定

下表列出阅读过的开源项目与具体版本。ChawDive 独立实现了交互逻辑，未将这些项目作为源码子树引入。

| 项目与文件 | 源码中值得保留的做法 | 在 ChawDive 的选择 |
|---|---|---|
| [UltraDive](https://github.com/ReallyFloppyPenguin/UltraDive/blob/ac121b5/ultradive/agent.py) | `_to_model_px` 将千分比映射到图像像素，`_execute` 区分指示与点击 | 坐标只转换一次，越界丢弃。只给模型回复文字和标记点两种输出 |
| [Wingmode](https://github.com/fursonek/wingmode/blob/51cad11/crates/wingmode-agent/src/pilot/mod.rs) | `TierPolicy::pick` 考虑控件树是否完整以及浏览器外壳 | 名称唯一时直接定位，重名时优先本地编号。方位不清时由用户选择编号 |
| [Freefall](https://github.com/walidboulanouar/freefall/blob/23c2f77/src/freefall/brain/loop.py) | `interrupt` 处理用户接管和未完成的目标切换 | 每次改口递增版本，旧回复不再显示。一次确认消费一个目标 |
| [QwenDive](https://github.com/SSS-Sunshine/QwenDive/blob/b1d63da/client/uia_inspector.py) | 从 UIA 读取控件边界和名称，客户端另有语音抢断 | 浮窗会改变前台窗口，所以始终通过已选窗口句柄查询。按钮执行前重新获取控件 |
| [Windows-MCP](https://github.com/CursorTouch/Windows-MCP/blob/1a45a3e/src/windows_mcp/uia/controls.py) | 通过 `ControlFromHandle` 和 InvokePattern 直接访问控件 | 直接调用 uiautomation 库，用户的物理鼠标保持原位。未注册 MCP |
| [openSkydive](https://github.com/ThinkFlowLab/openSkydive/blob/65662bc/bridge/openskydive_bridge/scope.py) | `OneApp` 约束可操作的应用范围 | Windows 原生层先绑定单窗口。模型看不到整张桌面，也没有代码执行接口 |
| [MiniSkydive](https://github.com/MiG-NJU/MiniSkydive/blob/3979e60/src/skydive_agent/api/skydive_session.py) | 语音未结束时可提前发出动作 | 首版只提前中断待办，完整转写后才解析请求。避免说到“发送……先别发”时抢跑 |
| [LocalDive](https://github.com/EschatiaLabs/localdive/blob/f885202/src/localdive/decide/engine.py) | 决策器可从首 token 概率中取置信度 | 测试用的本地推理服务没有在该请求中返回概率表。首版用明确条件和人工确认，不依靠模型自报置信度 |

## 本地证据

- Windows 启动入口回放 2 张按钮图、1 张表格和 1 张卡片图，共 14 条独立中文指路请求。JPEG 质量 75，1280 × 720。首个提示点落在目标矩形内 14 次，中位 1.406 秒。用时从传递测试图至收到视觉回复，包含 WSL 调用。经 WSL 直接发请求为 1.187 秒。每题一次，先前见过这些题，不能推断普遍正确率。其他项目测的是首个点击动作，不能直接排名。
- 实际练习窗口在 3840 × 2160 桌面上运行。一次视觉回复给出中心点，转换后与 UIA 按钮中心纵向相差约 23 个物理像素。视觉结果只做提示。先取消确认，再次请求后由程序模拟按下确认按钮，目标窗口反馈“练习回调 · 保存”。一次早期测试中按钮被遮挡，调用被拒。最后测试只对练习窗口置顶，保留遮挡检查。
- 语音链路按 512 个样本分块回放三条本地合成语音。静音阈值 270 ms 会把“先停一下，不要发送”拆成两句，调整为 460 ms 后，原环境能完整转写三条。公开版的独立安装复测中，三个关键词都被识别，但“先停一下”被转写为“坚停一下”。该测试只验证分句和关键词，尚需真人复测。
- 离屏界面检查覆盖指引、跟进、确认、延迟回复、停止与换窗。格式测试覆盖 Markdown 包裹、非法坐标和额外动作。语音识别、视觉定位和测试窗口调用分别验证过，尚未验证真人连续对话的端到端表现。

## 同名控件与改口

同名按钮的编号绑定到当次窗口中可见、可用的按钮集合。用户改口时清空待确认动作，保留该组按钮供再次选择。重新匹配和调用前均校验名称、UIA 运行时标识和边界。编号不是永久控件 ID。列表更新后，若应用复用了同一控件且其名称、位置和运行时标识都没变，仍需人核对对应的业务内容。

在 Windows 练习窗口中，先选右边的“查看”，进入待确认状态后改口选择左边，再次确认后收到左侧回调。离屏测试另验证了刷新、换窗和取消。同一轮用 Windows Huihui 合成 8 句后连续回放，两个方位短语都被误听，系统两次要求重新选择编号。补说“第二个”和“第一个”后均选对，停止后没有待执行动作。这验证了编号回退，未验证真人方位语音识别率。

## 下一步建议

优先用实际常用软件做三组可重复任务。让它只指路，立即改口到另一个控件，最后在确认前手动切换窗口。记录错目标、旧指令复活、首次反馈时间与确认后的实际变化。只有单步稳定后，再尝试滚动、文本输入和多步操作。若用户更在意实时语音，先验证真人停顿和回声，再考虑持续视觉更新。保留无网模型时的本地控件路径。
