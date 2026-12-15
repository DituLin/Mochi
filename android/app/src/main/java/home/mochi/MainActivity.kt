package home.mochi

import android.Manifest
import android.content.pm.PackageManager
import android.media.MediaPlayer
import android.os.Bundle
import android.os.SystemClock
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.*
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.repeatOnLifecycle
import java.io.File
import kotlinx.coroutines.*

enum class Screen { Home, Chat, Settings }

class MainActivity : ComponentActivity() {
    private val prefs by lazy { getSharedPreferences("mochi", MODE_PRIVATE) }
    val bridge by lazy { Bridge(prefs) }
    var page by mutableStateOf(Screen.Home)
    var phase by mutableStateOf(Phase.Rest)
    var online by mutableStateOf(false)
    var pairing by mutableStateOf(false)
    var listening by mutableStateOf(false)
    var messages by mutableStateOf(listOf<Message>())
    var pending by mutableStateOf<Turn?>(null)
    var error by mutableStateOf("")
    var caption by mutableStateOf("")
    var sleepy by mutableStateOf(false)
    var wake by mutableStateOf(false)
    var tailOn by mutableStateOf(false)
    var tailHost by mutableStateOf("")
    var tailStatus by mutableStateOf("")
    var login by mutableStateOf("")
    private var tailJob: Job? = null
    var cloudAllowed by mutableStateOf(false)
    var macAllowed by mutableStateOf(false)
    var engine by mutableStateOf(Asr.MAC)
    var sound by mutableStateOf(true)
    var peach by mutableStateOf(false)
    var alwaysOn by mutableStateOf(true)
    private var foreground = false
    private var lastActivity = 0L
    private var startAfterGrant = false
    private var playback: MediaPlayer? = null
    private var audio: Job? = null
    private var revision = 0
    private val speech by lazy { Voice(this, ::onWake, { listening = it }, {
        error = "麦克风或离线识别不可用，请检查权限"
        wake = false
        phase = Phase.Rest
    }, ::transcribe) }
    private val permission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { allowed ->
        if (allowed) {
            if (startAfterGrant) startListening() else { wake = true; save() }
        } else {
            error = "麦克风未授权，仍可使用文字会话"
            wake = false
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(statusBarStyle=androidx.activity.SystemBarStyle.dark(android.graphics.Color.TRANSPARENT))
        wake = prefs.getBoolean("wake",false) && permitted()
        engine = Asr.entries.firstOrNull { it.name==prefs.getString("engine",null) } ?:
            if(prefs.getBoolean("cloud",false)) Asr.CLOUD else Asr.MAC
        sound = prefs.getBoolean("sound",true)
        peach = prefs.getBoolean("peach",false)
        alwaysOn = prefs.getBoolean("always",true)
        save()
        pending = prefs.getString("pendingId",null)?.let { Turn(prefs.getString("pendingText","")!!,it) }
        if(pending!=null) error = "上一条消息尚未确认，可在会话中重试"
        tailHost=prefs.getString("tailHost","")!!
        if(prefs.getBoolean("tailOn",false)) configureNetwork(true)
        setContent { MochiApp(this) }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.RESUMED) {
                while (isActive) {
                    updateScreen()
                    if (bridge.paired && !pairing && phase != Phase.Thinking) refresh()
                    delay(if(online) 30000 else 6000)
                }
            }
        }
        lifecycleScope.launch {
            while (isActive) {
                delay(500)
                val elapsed = SystemClock.elapsedRealtime()-lastActivity
                if (shouldSleep(elapsed,phase)) rest()
                sleepy = phase==Phase.Rest && elapsed > 60000
                if (phase==Phase.Rest && elapsed>15000) caption=""
            }
        }
    }

    fun configureNetwork(enabled:Boolean) {
        val destination = serverUrl(tailHost)?.removePrefix("https://")
        if(enabled && (destination==null || !bridge.paired)) {
            tailStatus=if(!bridge.paired) "先通过局域网配对" else "请填写 Tailscale 地址"
            return
        }
        tailOn=enabled
        prefs.edit().putBoolean("tailOn",enabled).putString("tailHost",tailHost).apply()
        tailJob?.cancel()
        login=""
        bridge.tailRoute=null
        tailStatus=if(enabled) "正在启动…" else ""
        tailJob=lifecycleScope.launch {
            do {
                val status=withContext(Dispatchers.IO) {
                    runCatching { Tailnet.route(noBackupFilesDir.path+"/tailnet",if(enabled) destination!! else "") }
                        .getOrDefault("error")
                }
                if(!enabled) return@launch
                login=if(status.startsWith("https://login.tailscale.com/")) status else ""
                when {
                    status.startsWith("127.0.0.1:") -> {
                        bridge.tailRoute="https://"+status
                        tailStatus="已就绪，优先使用局域网"
                    }
                    status=="invalid" || status=="error" -> {
                        tailStatus=if(status=="invalid") "请输入 100.x 地址或完整的 ts.net 域名" else "组件暂不可用，请检查设备和网络"
                        tailOn=false
                        prefs.edit().putBoolean("tailOn",false).apply()
                        return@launch
                    }
                    else -> {
                        bridge.tailRoute=null
                        tailStatus=when {
                            login.isNotEmpty()->"等待登录授权"
                            status=="NeedsMachineAuth"->"等待管理员批准设备"
                            else -> "等待网络连接…"
                        }
                    }
                }
                delay(if(bridge.tailRoute==null) 3000 else 30000)
            } while(isActive)
        }
    }

    private suspend fun refresh() {
        val version = revision
        val rows = runCatching { withContext(Dispatchers.IO) { bridge.history() } }
        currentCoroutineContext().ensureActive()
        if (version != revision) return
        online = rows.isSuccess
        rows.onSuccess { messages = it; cloudAllowed = bridge.cloudAvailable; macAllowed = bridge.localAvailable }.onFailure { if(it is BridgeError) error=it.message.orEmpty() }
    }

    fun pair(host: String, code: String) {
        if(pairing || phase==Phase.Thinking || pending!=null) return
        pairing = true
        error = ""
        revision++
        lifecycleScope.launch {
            try {
                withContext(Dispatchers.IO) { bridge.pair(host,code) }
                engine = Asr.MAC
                save()
                refresh()
                show(Screen.Home)
            } catch(e: Exception) {
                error = (e as? BridgeError)?.message ?: "连接失败，请核对 Mac 地址和网络"
            } finally { pairing = false }
        }
    }

    fun save() {
        prefs.edit().putString("engine",engine.name).remove("cloud").putBoolean("sound",sound).putBoolean("wake",wake)
            .putBoolean("peach",peach).putBoolean("always",alwaysOn).apply()
        updateScreen()
        if (!sound && phase==Phase.Speaking) rest()
        syncMic()
    }

    private fun updateScreen() {
        if (alwaysOn && getSystemService(android.os.BatteryManager::class.java).isCharging)
            window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }
    private fun permitted() = checkSelfPermission(Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED
    private fun syncMic() {
        speech.enable(foreground && page==Screen.Home && permitted() &&
            (phase==Phase.Listening || (wake && bridge.paired && pending==null && phase!=Phase.Thinking)), phase==Phase.Listening)
    }
    private fun touch() {
        lastActivity=SystemClock.elapsedRealtime()
        sleepy=false
    }
    fun show(next: Screen) {
        touch()
        page=next
        if(phase!=Phase.Thinking) rest()
        syncMic()
    }
    override fun onResume() {
        super.onResume()
        foreground=true
        touch()
        save()
    }
    override fun onPause() {
        foreground=false
        if(phase!=Phase.Thinking) rest()
        syncMic()
        super.onPause()
    }
    override fun onDestroy() {
        speech.dispose()
        super.onDestroy()
    }
    fun muteMic() {
        if(phase==Phase.Thinking) return
        wake=false
        rest()
        save()
        caption="麦克风已关闭"
        touch()
    }
    fun toggleWake() {
        if (!wake && !permitted()) {
            startAfterGrant=false
            permission.launch(Manifest.permission.RECORD_AUDIO)
        } else {
            wake=!wake
            if(!wake && phase==Phase.Listening) rest()
            save()
        }
    }
    private fun silence() {
        audio?.cancel()
        audio=null
        playback?.release()
        playback=null
    }
    private fun rest() {
        silence()
        phase=Phase.Rest
        syncMic()
    }
    private fun startListening() {
        touch()
        silence()
        error=""
        caption=""
        phase=Phase.Listening
        syncMic()
    }
    fun mic() {
        if (phase==Phase.Thinking) return
        if (pending!=null) { show(Screen.Chat); return }
        if (!bridge.paired) { show(Screen.Settings); return }
        if (phase==Phase.Listening) { rest(); caption=""; return }
        if (phase==Phase.Speaking) {
            speech.enable(false)
            startListening()
            return
        }
        if (!permitted()) {
            startAfterGrant=true
            permission.launch(Manifest.permission.RECORD_AUDIO)
        } else startListening()
    }
    private fun onWake() {
        if (!foreground || page!=Screen.Home || !wake || pending!=null || !bridge.paired) {
            speech.enable(false)
            return
        }
        startListening()
    }
    private fun transcribe(pcm: ByteArray) {
        if(phase!=Phase.Listening || pcm.isEmpty()) { rest(); return }
        val selected=activeAsr(engine,macAllowed,cloudAllowed)
        phase=Phase.Thinking
        caption="正在转成文字…"
        syncMic()
        lifecycleScope.launch {
            val raw=try {
                if(selected==Asr.PHONE) speech.offline(pcm)
                else withContext(Dispatchers.IO) { bridge.transcribe(pcm,selected) }
            } catch(e:CancellationException) { throw e }
              catch(e:Exception) { null }
            caption=""
            rest()
            if(!foreground || page!=Screen.Home) return@launch
            if(raw==null) {
                error=when(selected) {
                    Asr.MAC -> "Mac 转写暂不可用，请重试或选择手机离线"
                    Asr.CLOUD -> "OpenAI 转写失败，请检查额度或选择本地转写"
                    Asr.PHONE -> "手机转写失败，请重试"
                }
                return@launch
            }
            val text=wakeCommand(raw) ?: raw.trim()
            if(text.isBlank()) startListening()
            else if(text.length<=4096) send(text)
        }
    }
    internal fun heard(raw: String, complete: Boolean) {
        if(!complete) return
        if(phase!=Phase.Listening) {
            if(wakeCommand(raw)==null) return
            onWake()
        }
        val text=wakeCommand(raw) ?: raw
        if(phase==Phase.Listening && text.isNotBlank()) send(text)
    }
    fun send(text: String) {
        if (phase==Phase.Thinking || text.isBlank() || text.length>4096) return
        if (!bridge.paired) { show(Screen.Settings); return }
        val turn = pending ?: Turn(text.trim())
        val speak = page==Screen.Home
        pending=turn
        revision++
        error=""
        caption=turn.text
        phase=Phase.Thinking
        syncMic()
        lifecycleScope.launch {
            try {
                val reply=withContext(Dispatchers.IO) {
                    // Persist the id before dispatch so a restart can safely retry a write.
                    val saved=prefs.edit().putString("pendingId",turn.id).putString("pendingText",turn.text).commit()
                    if (!saved) throw BridgeError("请检查手机存储空间，消息尚未发送")
                    bridge.send(turn)
                }
                online=true
                discardPending()
                messages=messages+Message(true,turn.text)+Message(false,reply)
                caption=reply
                touch()
                if(speak && foreground && page==Screen.Home && sound) read(reply)
                else rest()
                refresh()
            } catch(e: Exception) {
                error=(e as? BridgeError)?.message ?: "未收到回执，请重试原消息"
                online=false
                rest()
            }
        }
    }
    fun discardPending() {
        pending=null
        prefs.edit().remove("pendingId").remove("pendingText").apply()
        error=""
    }
    private fun read(reply: String) {
        phase=Phase.Speaking
        syncMic()
        audio=lifecycleScope.launch {
            try {
                val file=File.createTempFile("mochi",".wav",cacheDir)
                try {
                    withContext(Dispatchers.IO) { file.writeBytes(bridge.speech(reply)) }
                    val player=MediaPlayer()
                    playback=player
                    player.setDataSource(file.path)
                    player.setOnCompletionListener { if(it===playback) { speech.enable(false); startListening() } }
                    player.setOnErrorListener { _,_,_-> rest(); true }
                    player.prepare()
                    player.start()
                } finally { file.delete() }
            } catch(cancel: CancellationException) { throw cancel }
            catch(e:Exception) { rest(); error="朗读不可用，可查看文字回复" }
        }
    }
}
