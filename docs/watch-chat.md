# 边看边聊的配置和测试

## 窗口和模型

在浮窗选定窗口后开启「持续看屏」。模型服务按 [README](../README.md) 配置。主动提问支持 Chat Completions 的 SSE 增量输出。若服务只支持非流式请求，可在本机 `vision.json` 加入 `"stream": false`。系统按整句朗读，最后一个未完句等完整回复校验后再读。已经播出的声音无法撤回，最终格式不合法时停止后续朗读。

- 看图问答保留最近四轮文字及一次自动观察摘要。当前截图优先。停止、切换窗口或明确清空对话时清除这份本地记录。自动观察不会把每一帧都写成新一轮问答。
- 视觉服务返回 408、429、5xx 或超时等临时错误时，观察模式在约 3 秒和 6 秒后各允许一次重试，依然要求画面稳定。取当前窗口的新图，停止后不重试。认证、配置和格式异常需要人工排查。
- 自动观察的单次请求上限为 26 秒。主动提问允许等待更久，约 3 秒后显示计时，可随时插话。超过 115 秒中止请求。按需提问未开启持续观察时不自动重发。
- 「盯进度」和 UIA 本机定位均可在没有视觉模型时使用。只有当前按钮组、运行时标识和位置仍匹配，才会沿用本机控件回答“它在哪边”。图片坐标不能授权点击。

## 可选的 WSL Kokoro 语音

Windows 默认直接用 SAPI，无需安装额外依赖。以下方案适合已有 WSL2、NVIDIA GPU 和本地 Kokoro 多语种模型的机器，主程序与语音模型进程分开安装。程序不下载模型或开启网络监听。

1. 在 WSL 独立 Python 3.11 虚拟环境中安装 `sherpa-onnx==2.0.4`、`numpy==2.2.6`、`scipy==1.15.3`。使用多语种 Kokoro v1.0 的 sherpa-onnx 格式，目录应有 model.onnx、voices.bin、tokens.txt、中英文词典和中文数字、日期、电话 FST，具体文件名见 [worker](../tools/kokoro_worker.py)。请按模型来源核对许可。
2. CUDA 需要相匹配的 ONNX Runtime 和 CUDA 运行库。这里验证了 [sherpa-onnx 2.0.4 官方 Linux x64 GPU 发行包](https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.4) 的 CUDA 12.x、cuDNN 9.x、ORT 1.28.2 组合。仅在语音专用虚拟环境中备份 Python 包 `sherpa_onnx/lib/libonnxruntime.so`，用该发行包的同名库及同目录的 `libonnxruntime_providers_*.so` 配套替换。系统 CUDA 不变。所需库搜索路径只在 worker 中设置。没有 GPU 时可先用 `cpu` 验证模型，较慢的合成会触发系统语音回退。
3. 创建本机 `~/.config/chawdive/speech.json`，将路径替换为实际位置。仅引用可信的本地解释器和库。下例假设 CUDA 依赖已能从系统路径加载。

```json
{
  "python": "~/.local/share/chawdive/speech/bin/python",
  "model_dir": "~/.local/share/chawdive/kokoro-multi-lang-v1_0",
  "provider": "cuda",
  "libraries": [],
  "voice": 47,
  "speed": 1.0
}
```

4. 在 WSL 产品仓库执行 `python3 tools/kokoro_worker.py </dev/null`，应完成一次内存合成并打印 `ready`。若配置 CUDA 但未加载提供程序，预热检查会失败。确认后运行 `python3 launch.py --deploy`，再打开 Windows 客户端。移走 speech.json 并重新部署即可停用。
5. 启用朗读时启动本机进程，关闭朗读或退出时释放。它只接收要朗读的文字，返回 16 kHz 单声道 PCM。冷启动期间使用系统语音。若单句等待超过 1.2 秒，关闭本轮神经语音进程并改用 SAPI，重新开启朗读后再尝试。已打断的句子即使稍后合成完毕也不会重新播放。

## 复测顺序

- `ChawDive.cmd --ui-check` 离屏模拟输入、分段回复、抢断、超时恢复和窗口切换，不打开音频设备。
- `ChawDive.cmd --duplex-check` 在内存里模拟回声和插话。该检查使用 SAPI 合成样本，不依赖 Kokoro。
- `ChawDive.cmd --chat-check` 发送两张内置测试图片。第二张图把保存按钮从右移到左，问题只用“它”来指代。打印首段可见文字与完整回复的用时，核对两次落点。需要视觉模型，可能产生费用。
- `ChawDive.cmd --live-model-check` 创建练习窗口，发送该窗口的实际画面，检查进度变化和停止后不再发图。需要视觉模型，可能产生费用。

上述检查都不验证真人收音、外放听感和长时间使用效果。
