package home.mochi

import java.net.URI

enum class Phase(val title: String) {
    Rest("小墨"), Listening("我在听"), Thinking("想一想"), Speaking("正在回答")
}

fun shouldSleep(silenceMs: Long, phase: Phase) = phase == Phase.Listening && silenceMs >= 15000

fun wakeCommand(text: String): String? {
    val prefix=Regex("""^(?:你好[，, ]*小[墨莫默沫末磨]|小[墨莫默沫末磨]小[墨莫默沫末磨]|hey[ ,]+mochi\b)[，。！？、,.!?\s]*""",RegexOption.IGNORE_CASE)
    val match=prefix.find(text.trim()) ?: return null
    return text.trim().drop(match.value.length).trimEnd('。','！','!')
}

fun serverUrl(raw: String): String? = runCatching {
    val uri = URI("https://" + raw.trim())
    require(uri.host != null && uri.userInfo == null && uri.path.isEmpty())
    require(uri.query == null && uri.fragment == null && (uri.port == -1 || uri.port in 1..65535))
    "https://" + uri.host + ":" + (if (uri.port == -1) 18792 else uri.port)
}.getOrNull()

enum class Asr { MAC, PHONE, CLOUD }

fun activeAsr(selected:Asr, mac:Boolean, cloud:Boolean):Asr = when(selected) {
    Asr.MAC -> if(mac) Asr.MAC else Asr.PHONE
    Asr.CLOUD -> if(cloud) Asr.CLOUD else Asr.PHONE
    Asr.PHONE -> Asr.PHONE
}
