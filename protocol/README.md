# 家庭会话协议 v1

Mac 只提供 HTTPS POST，默认 18792。请求和响应均为 UTF-8 JSON。服务器持久化自己的 P-256 证书。配对时先取得证书 SHA-256 的小写十六进制摘要 pin，再使用该 pin 验证发送配对请求的连接。配对后所有请求固定使用配对时的 pin，拒绝重定向。

令 H(k, x) 表示 HMAC-SHA256，键与消息均采用 UTF-8 编码，返回小写十六进制。配对码 code 为 Mac 随机生成的 16 位小写十六进制字符串。手机发给 /pair 的 proof 为 H(code, pin)。设备令牌为 H(code, "device:" + pin)。服务端响应 verified 为 H(设备令牌, "verified")。只有通过确认后手机才保存令牌。其余请求带 Authorization Bearer 令牌。

| 路径 | JSON 输入字段 | 返回字段 |
| --- | --- | --- |
| /pair | proof | verified |
| /history | 空对象 | messages，cloud |
| /chat | id 为 32 位小写十六进制，text 最多 4096 字符 | answer |
| /speech | text | wav 为 Base64 PCM WAV |
| /transcribe | pcm 为 Base64 单声道 16 kHz 16 位小端采样 | text |

服务按顺序处理家庭会话。重试时复用 id 及原文，已完成的请求直接返回原回执。不同正文不可共用 id。认证失败返回 401，转写关闭或超限返回 403。服务端未确认回执时不承诺操作未执行。新的会话消息会得到新的 id。
