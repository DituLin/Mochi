# Mochi · 小墨

为家里常驻的一台 Android 手机设计。手机显示会呼吸、眨眼和打盹的小精灵，家人共享一段对话。所有对话由 Mac mini 的 Hermes 处理，微信、Discord 的会话和配置保持独立。

## 安装与配对

当前开发版 0.2.0 包含新的[语音方案、Mac 本地安装和实测报告](docs/voice.md)。

这是 Android 9 以上的开发测试版。在项目目录中执行以下步骤。首次使用以家庭局域网为准，Mac 和手机连接同一可信 Wi-Fi。服务端依赖 Hermes standalone 和 Atrium 适配器。仓库不包含用户配置、家庭档案或密钥。

当前版本使用 Hermes 的 Python 环境（含提供 `mcp.server.MCPServer` 的 MCP SDK），家庭功能复用其 `plugins/weixin` 目录下的 `atrium_weixin_family`、`atrium_weixin_milk_query` 和 `atrium_weixin_iot_reply` 模块。这些外部模块和 Atrium 授权文件需要另行配置。Android 客户端可独立编译。

可选的 `server/mochi.local.json` 支持 `member_alias`、`timezone` 和 `asr_daily_seconds`。分别用于识别奶量查询中的称呼、指定家庭 IANA 时区和限制每日云端转写时长。省略时区时使用 Mac 的系统时区。此文件只保存在本机。

1. 将 APK 安装到手机，打开「小墨」。连接 USB 后可用 `adb install -r android/app/build/outputs/apk/debug/app-debug.apk`。
2. 在 Mac 上确认 Wi-Fi 地址。下例假定 Wi-Fi 使用 en0。也可以将 BIND 设为实际的局域网 IP。仅需模拟器时用 `server/mochi serve` 和 `adb reverse tcp:18792 tcp:18792`，手机端填 127.0.0.1。

```sh
BIND="$(ipconfig getifaddr en0)"
test -n "$BIND" && echo "$BIND" && server/mochi serve --bind "$BIND"
```

3. 保持服务运行，在同一项目目录另开终端，执行 `server/mochi pair`。手机右上角设置中填 Mac 的 IP 和 16 位配对码。默认端口 18792。配对码十分钟有效，只能使用一次。
4. 点麦克风并授予录音权限。需要免触摸使用时，在设置中开启「你好小墨」。第一次加载模型可能稍慢。长按小墨关闭麦克风。退出前台停止拾音。
5. 对小墨说「你好小墨」，等它显示「我在听」，再说「鱼缸温度」。点左下角可查看完整对话。朗读时可以点击中间按钮打断。回答后继续聆听，静默 15 秒结束。闲置约一分钟后角色打盹。

默认服务只监听回环地址。手机正式使用时需按上面的方法指定家庭网卡。Mac 需要保持唤醒，目前服务随终端运行，没有安装登录项。不要把端口映射到公网。设备遗失时执行 `server/mochi revoke` 统一撤销配对。配对信息和家庭文字记录保存在 Mac 的 `~/.mochi`，所有命令使用同一个 `--state` 目录。换手机重新配对即可读取最近的家庭消息。

## 语音、费用与隐私

- 手机用 Zipformer 识别唤醒词，Silero VAD 断句。对话默认优先 Mac 本地 Qwen3-ASR 1.7B，也可选择手机 SenseVoice 或 OpenAI 云端，用 macOS 本地 Tingting 声音合成回答。没有常驻云端语音流。聊天和工具请求均使用 Hermes 配置的文本模型，按账户实际用量计费。APK 内没有 OpenAI 密钥。
- 可选的 OpenAI 录音转写需在 Mac 的本地配置设置 `asr_daily_seconds` 为正整数，重启小墨服务，再选择 App 的「OpenAI 云端」。例如设置 180 表示全家每天最多提交 180 秒。默认 0。环境变量 `MOCHI_ASR_DAILY_SECONDS` 优先于本地配置。按家庭时区的日期计数，每次向上取整，失败请求保留已预扣秒数。这个上限只控制音频时长，不限制文本模型的费用。
- 默认模型为 `gpt-transcribe`，可用 `MOCHI_ASR_MODEL` 指定兼容模型。参见 [OpenAI 录音转写文档](https://developers.openai.com/api/docs/guides/speech-to-text)。云端模式只发送主动聆听阶段的音频，每段最多 25 秒，唤醒阶段仍在本机。先说「你好小墨」，等出现「我在听」后再说指令，或点击麦克风后说话。唤醒词和指令可连说。唤醒词尾音可能包含在对话片段中。转写失败时显示错误，不自动重发。
- 所有配对设备共享会话和操作权限，语音识别不区分说话人。Hermes 使用最近 12 轮对话。一般聊天、工具请求及返回的观测结果可能发送给配置的文本模型。对于可本地识别的单笔奶量和当天或昨天的简短统计请求，服务保留本地回执，并从模型的后续历史中隐藏该轮内容。复杂问法、自由文本和可选云端转写不在此保护范围内。「私密」控制 Atrium 的电视展示，家人仍能看到小墨的聊天记录。

## Hermes 家庭工具

Android 只发送会话消息。Mac 上的小墨服务为每轮对话创建 Hermes AIAgent，仅开放 `family_assistant` 的七个工具。通过独立的进程注册，不更改 Hermes 其他入口的工具配置。家庭设备不能运行任意 shell、输入网址、读取个人记忆或工作区文件。

| 功能 | 示例 | 执行方式 |
| --- | --- | --- |
| Mac 存储 | Mac 还有多少空间 | 本机 Mac Control MCP |
| 打开应用 | 打开计算器 | 同一 MCP，仅允许计算器、日历、音乐、Spotify 和 YouTube 首页 |
| Spotify | 播放 BINGO、播放音乐、暂停音乐、上一首、下一首、Spotify 状态 | 同一 MCP 使用点歌扩展、系统媒体会话和 Hermes Computer Use |
| 服务状态 | Atrium 和 NAS 正常吗 | Atrium MCP |
| 传感器 | 鱼缸水温、温湿度计湿度 | Atrium MCP |
| 奶量统计 | 今日奶量、昨天奶量 | 已配置成员的 Atrium 读取接口 |
| 单笔喂奶 | 奶量 100 ml、记录奶量一百毫升、母乳 90 ml 私密 | Atrium 写入接口，按原文解析，以回执为准 |

Mac Control MCP 通过本机标准输入输出通信。新增操作可在 `server/hermes_family/mac_mcp.py` 实现，再在 `tools.py` 中限定家庭可用的参数和返回数据，重启服务即可。手机端无需更新。写入使用本机配置的成员，沿用原电视展示规则。重试同一条消息使用相同的写入标识，重新发一条会产生新标识。

## Spotify 网页应用

支持 Chrome 在 Mac 上安装的独立 Spotify 网页应用（PWA）。保持该窗口打开并登录，确保底部播放器有可播放的内容。系统媒体会话和桌面控制仅针对独立应用。

如需在锁屏时继续控制当前队列，可用 `brew install media-control` 安装[系统媒体工具](https://formulae.brew.sh/formula/media-control)，然后重启服务。在解锁状态下先从独立网页应用播放一次，让它注册为 Mac 当前的媒体来源。Mac 需要保持唤醒。小墨查询当前媒体会话，播放和暂停指令下发前再次比对网页应用的标识和进程。工具控制的是当前媒体来源，在最后一次核对与发送之间，切换来源仍存在极短的竞争窗口。请避免同时操作其他播放器。收到指令后小墨会回读状态，不自动重试或切换播放器。

如果系统当前媒体会话不属于 Spotify，继续播放、暂停和查询当前队列可能需要解锁。上一首和下一首仍需要桌面可用。小墨不会更改锁屏设置、解锁或在解锁后补播。

在 Mac 上安装 Hermes 提供的 Computer Use 驱动，运行以下命令。授权时由机主确认 CuaDriver 的「辅助功能」和「屏幕与系统录音」。这些权限可以读取和操作桌面，授权前请核对系统提示中的应用身份。

```sh
hermes computer-use install
hermes computer-use permissions grant
hermes computer-use permissions status
hermes computer-use doctor
```

本机验证使用 Hermes 1.0.2 与 CuaDriver 0.52.0。若权限向导报告找不到 `/Applications/CuaDriver.app`，请检查 `hermes computer-use status` 显示的安装位置，使用同一份已签名的应用安装到「应用程序」，再重新运行向导。

当未找到合适的系统媒体会话或需要切歌时，Mac Control MCP 在桌面解锁时调用 Hermes 原生 Computer Use 驱动，保留标准或限定权限模式。桌面操作限于查询播放状态、播放、暂停、上一首和下一首。实际操作还需匹配当前消息中的明确指令。控制器核对 Spotify 网页应用标识、进程和窗口，只读取该窗口的辅助功能控件，按播放栏按钮执行后台操作。它不会将桌面截图、窗口标题或控件列表发给文本模型，也不会发送全局按键或读取浏览器 Cookie。播放、暂停会回读按钮状态，切歌仅确认指令是否发出，不自动重复。

无需另接 Spotify API 或 OAuth。可用动作取决于当前网页按钮。已安装网页应用时始终优先使用它，关闭后会提示重新打开。仅在未安装网页应用时才尝试已安装的 Spotify 桌面版（需允许自动化）。

### 按歌名点播

1. 在仓库根目录运行 `python3 -B server/install-spotify-extension.py`。使用稳定安装路径的 Python，移动或升级解释器后如连接失败需重新安装本机组件。
2. 在 Chrome 的 `chrome://extensions` 开启开发者模式，加载已解压的 `extension/spotify` 目录，刷新已登录的 Spotify 网页应用。保留该目录。更新扩展代码后重新加载扩展并刷新 Spotify。
3. 重启小墨服务，然后说「小墨，播放 BINGO」或「播放周杰伦的晴天」。BINGO、B-I-N-G-O 和宾果默认搜索 Super Simple Songs 的《Bingo》。只说「播放音乐」会继续当前队列。

点歌通过 Chrome Native Messaging 和当前用户目录下的 Unix 套接字通信，不另开网络端口。扩展只在 `https://open.spotify.com/` 运行。它优先选择一个独立播放器，若只有一个普通 Spotify 标签页也能使用。多个候选窗口会停止操作。搜索词会发给 Spotify，页面会切换到搜索结果。使用锁屏点歌需保持 Mac 唤醒、Chrome 运行且 Spotify 已登录。

小墨从本轮原话提取歌名和可选歌手，按页面顺序选择首个完整匹配项。播放栏必须显示正在播放，歌名、歌手和曲目编号需匹配。页面不提供曲目编号时核对专辑编号。广告、账号播放限制或页面改版可能导致无法确认，工具不会自动重复点击或改为继续播放。

## 可选 Tailscale

已配对后，在设置中填写 Mac 的 Tailscale IPv4 地址或完整的 `设备名.网络名.ts.net`，再打开内置连接。按提示用浏览器授权。Mac 上的服务必须也能从相应的 Tailscale 地址访问。可通过已安装的 Tailscale Serve 指向本机相同服务，或在受控网络中把服务器绑定到可达的接口。用 TCP 转发保留原 TLS 证书。App 优先尝试局域网，刷新历史遇到网络错误时尝试内置连接。

仅 ARM64 版本内置 [Tailscale tsnet](https://tailscale.com/docs/features/tsnet)。关闭时不启动节点，开启时只为指定服务器建立转发，不接管全机 VPN。测试覆盖库加载、关闭和非法地址拒绝，真实授权和外网切换需设备验收。

## 从源码构建

需要 JDK 21、Android SDK 36、NDK 27.0.12077973、Go 和 Python 3。命令按 Apple Silicon Mac 编写。

```sh
export JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"
export ANDROID_HOME="$HOME/Library/Android/sdk"
cd android
python3 model.py
./sound-test.sh
./tailnet/build.sh
./gradlew testDebugUnitTest assembleDebug assembleDebugAndroidTest
```

Android 转写、唤醒和断句使用 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 2.0.4。用 Python 3.11 以上运行 model.py，按固定 SHA-256 校验下载的 AAR 和模型包。生成的模型、测试音频和 ARM64 库未放入 Git。正式分发前应核对模型来源、许可和签名。

## 测试边界

在项目目录中，用 Hermes 当前环境中的 Python 执行以下命令。冒烟测试会调用配置的文本模型，读取网页播放器状态和家庭服务，不执行播放、打开应用或家庭写入。

```sh
export HERMES_HOME="$HOME/.hermes-standalone" HERMES_DISABLE_LAZY_INSTALLS=1
cd server
export PYTHONPATH="$PWD:$HERMES_HOME/hermes-agent"
PYTHON_BIN=("$HERMES_HOME"/installs/*/environments/*/venv/bin/python(Nom))
"$PYTHON_BIN[1]" -m unittest
node --test test_spotify_extension.cjs
"$PYTHON_BIN[1]" smoke.py
```

在独立模拟器安装应用和测试 APK 后，执行 `adb shell am instrument -w home.mochi.test/androidx.test.runner.AndroidJUnitRunner`。仅在专用、已配对测试设备中加入 `-e household yes`，该用例会授予测试 App 录音权限、切换开关、读取鱼缸状态并写入一轮测试会话。模型测试使用 macOS 合成语音，交互测试从识别结果开始，播放完成事件不代表物理扬声器音质通过验收。

红米验收还需检查两三米拾音、电视误唤醒、回声、多人插话、断网恢复、屏幕温度、24 小时耗电及充电保护。当前版本未接入附件、自动化日程、实时双工云语音和完整角色包。暂时不作为生产服务常驻。

## Android 35 模拟器实测

![小墨横屏](docs/previews/landscape.png)

[竖屏](docs/previews/home.png) · [语音](docs/previews/listening.png) · [设置](docs/previews/settings.png) · [Hermes 实际回复](docs/previews/hermes.png)

2026-12-14 的开发版输出在 `dist/Mochi-0.1.0-debug.apk`，签名方案 v2。3 个 JVM 测试、3 个 Android 设备测试、55 个 Python 测试、4 个扩展测试和 1 个 Go 测试通过。Android Lint 报告 0 个错误、16 个警告，包含自定义证书校验、依赖版本和 Kotlin 扩展建议。正式开放跨网访问前仍建议复核配对协议和设备存储。Mac 上通过真实 Hermes 会话验证了 Spotify 网页播放器的播放和暂停，最终恢复暂停。已禁用桌面点击验证系统媒体播放和暂停，并用合成中文音频测试 OpenAI 转写。真实锁屏下已用 Hermes 验证从 Spotify 首页搜索并播放 Super Simple Songs 的《Bingo》，系统媒体会话确认进度后暂停。未实测上一首、下一首、真实家庭写入、Tailscale 登录或远场人声转写。
