# 小墨 0.2.0 语音验收

## 如何选择

在「设置 → 语音与陪伴 → 对话转写」中选择。首次安装优先家庭服务器，旧版本已经打开的云端转写偏好会保留。服务端未提供选定引擎时，当前使用手机离线。单次转写发生错误时只显示提示，不把同一段音频再次投递给其他引擎。

- **家庭服务器**只把对话音频发到已配对 Mac 的 `/transcribe/local`。Qwen3-ASR 独立进程按需启动，首次加载较慢，后续复用，不调用 OpenAI 转写。Mac 重启后需重新加载。
- **手机离线**使用 SenseVoice Small INT8。首句需加载约 228 MiB 的模型。录音留在手机，转写出的文字仍须连接家庭服务才能对话。
- **OpenAI 云端**由用户主动选择，经 Mac 的 `/transcribe` 提交给 OpenAI，受每日录音时长上限约束。仅这一模式消耗云端转写额度。

三种模式都由手机用 Zipformer KWS 检测「你好小墨」「小墨小墨」或「Hey Mochi」。唤醒后保留从最后一个关键词音素附近起的短缓冲，最多约 448 毫秒，可能包含唤醒词尾音。Silero VAD 根据停顿断句，转写单段上限 25 秒。退出前台或长按小墨可停止拾音。对话文字交给 Hermes 时仍可能使用付费模型。

## 在 Apple Silicon Mac 安装

在项目根目录使用 uv 和 Python 3.12。首次安装需要下载模型。模型权重和运行库不入库，脚本在下载完成后核对固定版本的权重哈希。

```sh
ASR="$HOME/.mochi/asr"
mkdir -p "$ASR"
uv venv --python 3.12 "$ASR/env"
uv pip install --python "$ASR/env/bin/python" -r server/asr-requirements.txt
"$ASR/env/bin/python" server/get_qwen.py
```

启动新版服务。若使用运行副本管理登录自启，需要同步更新 `bridge.py`、`asr_worker.py` 和 `local_asr.py` 并重启该服务。保留原有的私有配置与配对数据库。检查手机上的家庭服务器选项是否可用。测试时使用 Android 设备上的已配对开发版及配套测试 APK，命令如下。

```sh
adb shell am instrument -w -e class 'home.mochi.OfflineTest#keywordVadAndPhone' home.mochi.test/androidx.test.runner.AndroidJUnitRunner
adb shell am instrument -w -e localAsr yes -e class 'home.mochi.OfflineTest#pairedLocalTranscription' home.mochi.test/androidx.test.runner.AndroidJUnitRunner
```

第二项读取已配对家庭的历史接口确认能力，仅提交合成音频，不发送聊天或执行家庭操作。部分系统会冻结长时间在后台的测试进程，可以分开执行。

## 2026-12-15 对比结果

Mac mini M4、32 GB，6 条普通话家庭指令分别用 Tingting 生成原音、衰减叠加回声与白噪声、叠加合成和弦，共 18 段。评分按整句一致，忽略大小写、标点和空格，将「一百一十」和「110」视为相同。用同一批输入比较拟部署的不同配置，Fun-ASR 和 Qwen 传入家庭词表。计时仅包含模型推理，去掉首句后取中位数。峰值为进程 RSS，不等于 GPU 在内的全部内存。

| 配置 | 原音 | 回声噪声 | 和弦 | 热推理中位数 | 峰值 RSS |
|---|---:|---:|---:|---:|---:|
| SenseVoice INT8，CPU 4 线程 | 5/6 | 4/6 | 4/6 | 36 ms | 852 MiB |
| Fun-ASR Nano INT8，CPU 4 线程 | 6/6 | 5/6 | 6/6 | 246 ms | 2362 MiB |
| Qwen3-ASR 1.7B 4-bit，MLX | 6/6 | 6/6 | 6/6 | 252 ms | 1713 MiB |

Qwen 加载约 3 秒，首句约 1.51 秒。Fun-ASR 在回声样本上识别错了人名。原测试使用本机私有称呼，公开脚本用虚构姓名，复测分数可能不同。SenseVoice 有时将「一下」识别为「以下」，也有英文歌名拼写偏差。所有模型都保留了本组测试的否定词和奶量数值。

OnePlus 6T、Android 11 实测通过唤醒、非唤醒对照、断句、手机离线识别、局域网认证与 Mac 转写。未测真实家庭成员口音、远场拾音、真实音乐或电视干扰、长时间误唤醒率、耗电和发热。以上小样本结果不能推算这些表现。

### 复测

在同一测试目录下解压 [sherpa-onnx 语音模型](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) 中的 `sherpa-onnx-funasr-nano-int8-2025-12-30.tar.bz2` 和 `sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2`，将 `qwen` 指向已下载的 [MLX 量化模型](https://huggingface.co/mlx-community/Qwen3-ASR-1.7B-4bit)。从该目录运行 `python /path/to/server/bench_asr.py sense` 和 `fun`，使用 sherpa-onnx 2.0.4、numpy、soundfile。最后用前述 MLX 环境运行同一脚本，参数为 `qwen`。脚本在当前目录生成并复用 sample0.wav 到 sample5.wav，应使用专用目录。
