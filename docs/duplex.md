# 本地全双工语音

开麦与朗读同时启用时，ChawDive 在播放期间保持麦克风输入。语音起点可以抢断输出，完整转写进入当前窗口的指令处理。识别使用 SenseVoice，朗读使用 Windows 系统语音或可选的 WSL Kokoro。当前按句合成流式文本，尚未接入端到端语音模型。

## 从两个项目复用的代码

文件头与 [NOTICE](../NOTICE) 标注了 Apache-2.0 源码版本和改动。

| 上游源码 | 在 ChawDive 中的用途 |
|---|---|
| [LocalDive echo.py](https://github.com/EschatiaLabs/localdive/blob/f885202d41086291237247573fabf5897fb53dd9/src/localdive/voice/echo.py) | [local_echo.py](../app/vendor/local_echo.py) 保留分块频域回声滤波器和残余抑制算法，内联 16 kHz 常量 |
| [LocalDive audio.py](https://github.com/EschatiaLabs/localdive/blob/f885202d41086291237247573fabf5897fb53dd9/src/localdive/voice/audio.py) | [local_player.py](../app/vendor/local_player.py) 提取 Microphone 和 AudioPlayer。使用默认设备、低延迟 512 样本回调，支持双通道选路及溢出通知 |
| [LocalDive 回声测试](https://github.com/EschatiaLabs/localdive/blob/f885202d41086291237247573fabf5897fb53dd9/tests/voice/test_voice_echo.py) | [test_local_echo.py](../tests/test_local_echo.py) 适配 unittest 并加入本项目播放块大小 |
| [openSkydive voice_decide.py](https://github.com/ThinkFlowLab/openSkydive/blob/65662bcb0bad9000170c051b13e02ec7bddb2e08/bridge/openskydive_bridge/voice_decide.py) | [openskydive.py](../app/vendor/openskydive.py) 提取短暂停词判断、文本规范化和近似片段匹配。可选 OpenCC 未安装时直接比较原字形 |

另从 LocalDive 的 [tts.py](https://github.com/EschatiaLabs/localdive/blob/f885202d41086291237247573fabf5897fb53dd9/src/localdive/voice/tts.py) 移植 Kokoro 初始化逻辑，加入中英文词典、可选 CUDA 和本地内存传输。从 openSkydive 的 [chat_wire.py](https://github.com/ThinkFlowLab/openSkydive/blob/65662bcb0bad9000170c051b13e02ec7bddb2e08/bridge/openskydive_bridge/chat_wire.py) 适配 SSE 事件和增量文本读取。见[配置和验证](watch-chat.md)。

[openSkydive 的 Windows 实现](https://github.com/ThinkFlowLab/openSkydive/blob/65662bcb0bad9000170c051b13e02ec7bddb2e08/src-tauri/src/voice/windows.rs) 用 Voice Capture DSP 和 WASAPI 管理设备。ChawDive 沿用 Python 和 PortAudio 的设备生命周期，以本程序的实际播放块作为参考，未移植 Rust 设备层，也不把系统所有输出当成参考。

## 音频流

1. [speaker.py](../app/speaker.py) 在工作线程中将文本按句转成内存音频。可选的本地神经语音输出经重采样后与 SAPI 共用播放队列和回声参考。输出回调把交给设备的样本同时交给滤波器。取消后丢弃未播放的队列和迟到的合成结果，设备已接收的声音可能仍会响一小段时间。
2. [duplex.py](../app/duplex.py) 在输入回调处配对录音和参考信号，最多排队 12 个 32 ms 块。溢出时丢弃积压，清空旧语句和回声估计。滤波器在第一段朗读时需要积累约 640 ms 的有效参考音频，刚开口时打断可能更慢。
3. [voice.py](../app/voice.py) 把滤波后的音频交给 Silero VAD 和 SenseVoice。VAD 起点直接中止朗读，临时字幕不授权执行。转写完成后，短暂停词优先。插话开始时仍在播放或刚播放过的句子参与近似回声匹配。重复朗读中的原话有可能被过滤。
4. 关闭双工会关闭听写和朗读，切换窗口仍会取消原窗口的待确认操作。双工开关和屏幕共享开关相互独立。

## 如何验证

在装好语音模型、具备中文系统语音的 Windows 上运行 `ChawDive.cmd --duplex-check`。它在内存中合成测试句，替换 PortAudio 输入输出设备，使用真实的播放队列、麦克风回调、回声滤波、VAD 和识别器。测试将扬声器声音按 80 ms 延迟混回模拟麦克风，再叠加一条延迟 103 ms 的反射路径。朗读约 2.5 秒后叠加“先停一下”，一秒停顿后继续说“保存按钮在哪里？”。

通过条件包括没有提前被纯回声打断、重叠时切断播放、切断后的输出块保持安静、在同一会话中识别出两句。打印的延迟按合成音频时间轴计算，从插入语音到清空队列，不能用来预测真实设备上的听感。

硬件验证需要另行在实际环境里进行。先确认说话时有电平，再让助手朗读并尝试插话。分别检查纯外放是否引起误触发、插话是否听清以及下一句能否正常接收。没有可测回声的录音无法证明滤波器有效。
