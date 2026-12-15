package home.mochi

import android.content.SharedPreferences
import org.json.JSONObject
import java.net.URL
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.UUID
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec
import javax.net.ssl.*

private fun ByteArray.hex() = joinToString("") { "%02x".format(it) }
private fun proof(key: String, value: String) = Mac.getInstance("HmacSHA256").run {
    init(SecretKeySpec(key.toByteArray(), "HmacSHA256"))
    doFinal(value.toByteArray()).hex()
}

data class Message(val user: Boolean, val text: String)
data class Turn(val text: String, val id: String = UUID.randomUUID().toString().replace("-", ""))
class BridgeError(message: String) : Exception(message)

class Bridge(private val prefs: SharedPreferences) {
    @Volatile var localAvailable = false
        private set
    @Volatile var cloudAvailable = false
    @Volatile var tailRoute: String? = null
    @Volatile private var useTail = false
    private fun endpoint() = (if (useTail) tailRoute else null) ?: serverUrl(address)!!
    val paired get() = prefs.contains("token")
    val address get() = prefs.getString("address", "")!!

    // First connection only discovers the certificate. The code authenticates both ends.
    private fun open(url: String, pin: String?, discover: (String) -> Unit = {}): HttpsURLConnection {
        val trust = object : X509TrustManager {
            override fun getAcceptedIssuers() = emptyArray<X509Certificate>()
            override fun checkClientTrusted(chain: Array<X509Certificate>, type: String) = throw CertificateException()
            override fun checkServerTrusted(chain: Array<X509Certificate>, type: String) {
                val cert = chain.first()
                cert.checkValidity()
                val actual = MessageDigest.getInstance("SHA-256").digest(cert.encoded).hex()
                if (pin != null && actual != pin) throw CertificateException("Mochi identity changed")
                discover(actual)
            }
        }
        val context = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), null) }
        return (URL(url).openConnection() as HttpsURLConnection).apply {
            sslSocketFactory = context.socketFactory
            hostnameVerifier = HostnameVerifier { _, session ->
                pin == null || MessageDigest.getInstance("SHA-256").digest(session.peerCertificates[0].encoded).hex() == pin
            }
            instanceFollowRedirects = false
            connectTimeout = 5000
            readTimeout = if (url.endsWith("/chat")) 105000 else 25000
            useCaches = false
        }
    }

    fun pair(address: String, input: String) {
        val code = input.lowercase().replace(" ", "").replace("-", "")
        val url = serverUrl(address) ?: throw BridgeError("请输入主机名或 IP，可带端口")
        if (!Regex("[0-9a-f]{16}").matches(code)) throw BridgeError("请填写 Mac 上的 16 位配对码")
        var pin = ""
        val probe = open(url, null) { pin = it }
        try { probe.connect() } finally { probe.disconnect() }
        check(pin.isNotEmpty())
        val token = proof(code, "device:" + pin)
        val result = post("/pair", JSONObject().put("proof", proof(code, pin)), url, pin, "")
        if (result.optString("verified") != proof(token, "verified")) throw BridgeError("无法验证 Mac 身份")
        val saved = prefs.edit().putString("address", address.trim()).putString("token", token)
            .putString("pin", pin).commit()
        if (!saved) throw BridgeError("配对信息保存失败，请检查存储空间")
    }

    private fun post(path: String, body: JSONObject, url: String = endpoint(),
                     pin: String = prefs.getString("pin", null)!!, token: String = prefs.getString("token", null)!!): JSONObject {
        val c = open(url + path, pin)
        try {
            c.requestMethod = "POST"
            c.doOutput = true
            c.setRequestProperty("Content-Type", "application/json")
            if (token.isNotEmpty()) c.setRequestProperty("Authorization", "Bearer " + token)
            c.outputStream.use { it.write(body.toString().toByteArray()) }
            when (c.responseCode) {
                200 -> return JSONObject(c.inputStream.bufferedReader().use { it.readText() })
                401 -> throw BridgeError("配对码已过期或无效，请重新配对")
                502 -> throw BridgeError("服务未确认结果，请重试原消息")
                else -> throw BridgeError("请求失败 · " + c.responseCode)
            }
        } finally { c.disconnect() }
    }

    fun history(): List<Message> {
        val response = try {
            post("/history", JSONObject(), serverUrl(address)!!).also { useTail=false }
        } catch (e: java.io.IOException) {
            val route = tailRoute ?: throw e
            post("/history", JSONObject(), route).also { useTail=true }
        }
        localAvailable = response.optBoolean("localAsr")
        cloudAvailable = response.optBoolean("cloud")
        val rows = response.getJSONArray("messages")
        return List(rows.length()) { i ->
            val row = rows.getJSONObject(i)
            Message(row.getString("role") == "user", row.getString("content"))
        }
    }

    fun transcribe(pcm: ByteArray, engine:Asr): String {
        require(engine != Asr.PHONE)
        val route = if(engine==Asr.MAC) "/transcribe/local" else "/transcribe"
        val body=JSONObject().put("pcm",android.util.Base64.encodeToString(pcm,android.util.Base64.NO_WRAP))
        return post(route,body).getString("text")
    }

    fun speech(text: String) = android.util.Base64.decode(post("/speech", JSONObject().put("text", text.take(350))).getString("wav"), android.util.Base64.DEFAULT)
    fun send(turn: Turn) = post("/chat", JSONObject().put("id", turn.id).put("text", turn.text)).getString("answer")
}
