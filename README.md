# Mochi · 小墨

为家里常驻的一台 Android 手机设计。手机显示会呼吸、眨眼和打盹的小精灵，家人共享一段对话。普通聊天由 Mac mini 的 Hermes 处理，微信、Discord 的会话和配置保持独立。

## 安装与配对

这是 Android 9 以上的开发测试版。在项目目录中执行以下步骤。首次使用以家庭局域网为准，Mac 和手机连接同一可信 Wi-Fi。服务端依赖 Hermes standalone 和 Atrium 适配器。仓库不包含用户配置、家庭档案或密钥。

当前版本需要 Hermes 的 Python 环境，以及其 `plugins/weixin` 目录下的 `atrium_weixin_family`、`atrium_weixin_milk_query` 和 `atrium_weixin_iot_reply` 模块。这些外部模块和 Atrium 授权文件需要另行配置。Android 客户端可独立编译。

可选的 `server/mochi.local.json` 支持 `member_alias` 和 `timezone` 两个字段。前者用于识别带称呼的奶量查询，后者填写 IANA 时区名称。省略时只匹配无称呼查询，使用 Mac 的系统时区。此文件只保存在本机。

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

- 默认在手机上用 Vosk 中文模型识别唤醒词和对话，用 macOS 本地 Tingting 声音合成回答。没有常驻云端语音流。普通聊天仍使用 Hermes 配置的文本模型，按账户实际用量计费。APK 内没有 OpenAI 密钥。
- 可选的 OpenAI 录音转写需要在 Mac 启动前设置 `MOCHI_ASR_DAILY_SECONDS` 为正整数，再打开 App 的「云端转写」。例如设置 180 表示全家每天最多提交 180 秒。默认 0。按家庭时区的日期计数，每次向上取整，失败请求保留已预扣秒数。这个上限只控制音频时长，不限制文本模型的费用。
- 默认模型为 `gpt-transcribe`，可用 `MOCHI_ASR_MODEL` 指定兼容模型。参见 [OpenAI 录音转写文档](https://developers.openai.com/api/docs/guides/speech-to-text)。云端模式只发送主动聆听阶段的音频，每段最多 25 秒，唤醒阶段仍在本机。转写失败时关闭云端并提示用户。
- 对话数据在家庭成员间共享。一般聊天使用 Hermes 的 AIAgent，禁用通用工具、个人记忆和工作区文件，带入最近 12 轮上下文。手机号或微信账号不承担家庭身份认证。语音识别不区分说话人。
- 家庭快捷指令由服务直接处理。支持「今日奶量」「昨天奶量」「鱼缸温度」「温湿度计湿度」等已有设备查询。「奶量 100 ml」「记录奶量一百毫升」「母乳 90 ml 私密」会写入现有配置指定的家庭成员。未加私密时沿用原有上电视规则。重试同一消息使用同一个写入标识，重新发一条会产生新标识。以 Atrium 回执为准。
- 「播放音乐」「暂停音乐」「上一首」「下一首」只发送固定的 Spotify 桌面指令。Mac 需先安装、登录 Spotify，并允许自动化。家庭共享端没有通用 shell 接口。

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

Vosk Android 0.3.75 来自 Maven Central。中文模型取自[公开镜像](https://huggingface.co/guloooovoooo/vosk-model-small-cn)，提取前校验本次固定的 SHA-256，只复制列出的数据文件。镜像哈希用于复现本次构建，未与官方压缩包交叉核验。生成的模型、测试音频和 ARM64 库未放入 Git。正式分发前应核对模型来源、许可和签名。

## 测试边界

在项目目录中，用 Hermes 当前环境中的 Python 执行以下命令。冒烟测试会只读访问家庭服务并发送一条简短的模型请求。

```sh
export HERMES_HOME="$HOME/.hermes-standalone" HERMES_DISABLE_LAZY_INSTALLS=1
cd server
PYTHON_BIN=("$HERMES_HOME"/installs/*/environments/*/venv/bin/python(Nom))
"$PYTHON_BIN[1]" -m unittest
"$PYTHON_BIN[1]" smoke.py
```

在独立模拟器安装应用和测试 APK 后，执行 `adb shell am instrument -w home.mochi.test/androidx.test.runner.AndroidJUnitRunner`。仅在专用、已配对测试设备中加入 `-e household yes`，该用例会授予测试 App 录音权限、切换开关、读取鱼缸状态并写入一轮测试会话。模型测试使用 macOS 合成语音，交互测试从识别结果开始，播放完成事件不代表物理扬声器音质通过验收。

红米验收还需检查两三米拾音、电视误唤醒、回声、多人插话、断网恢复、屏幕温度、24 小时耗电及充电保护。当前版本未接入附件、自动化日程、实时双工云语音和完整角色包。暂时不作为生产服务常驻。

## Android 35 模拟器实测

![小墨横屏](docs/previews/landscape.png)

[竖屏](docs/previews/home.png) · [语音](docs/previews/listening.png) · [设置](docs/previews/settings.png) · [Hermes 实际回复](docs/previews/hermes.png)

2026-12-14 的开发版输出在 `dist/Mochi-0.1.0-debug.apk`，签名方案 v2。3 个 JVM 测试、3 个 Android 设备测试、10 个 Python 测试和 1 个 Go 测试通过。Android Lint 报告 0 个错误、16 个警告，包含自定义证书校验、依赖版本和 Kotlin 扩展建议。正式开放跨网访问前仍建议复核配对协议和设备存储。真实家庭写入、真实 Tailscale 登录、云端录音转写和 Spotify 播放没有执行。
