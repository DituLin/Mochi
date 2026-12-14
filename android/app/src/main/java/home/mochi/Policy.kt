package home.mochi

import java.net.URI

enum class Phase(val title: String) {
    Rest("小墨"), Listening("我在听"), Thinking("想一想"), Speaking("正在回答")
}

fun shouldSleep(silenceMs: Long, phase: Phase) = phase == Phase.Listening && silenceMs >= 15000

fun wakeCommand(text: String): String? {
    val clean = text.replace(Regex("[，。！？、,.!?\\s]"), "")
    val match = Regex("^你好小[墨莫默沫末磨]").find(clean) ?: return null
    return clean.drop(match.value.length)
}

fun serverUrl(raw: String): String? = runCatching {
    val uri = URI("https://" + raw.trim())
    require(uri.host != null && uri.userInfo == null && uri.path.isEmpty())
    require(uri.query == null && uri.fragment == null && (uri.port == -1 || uri.port in 1..65535))
    "https://" + uri.host + ":" + (if (uri.port == -1) 18792 else uri.port)
}.getOrNull()
