package home.mochi

import android.annotation.SuppressLint
import android.content.Context
import android.media.*
import android.os.Handler
import android.os.Looper
import android.util.Log
import org.json.JSONObject
import org.vosk.Model
import org.vosk.Recognizer
import java.io.File
import java.io.ByteArrayOutputStream
import java.util.concurrent.Executors

/** No microphone runs outside the foreground activity. Wake detection is always local. Cloud segments start after explicit activation. */
class Voice(private val context: Context, private val event: (String,Boolean)->Unit,
            private val ready: (Boolean)->Unit, private val error: ()->Unit,
            private val segment: (ByteArray)->Unit = {}) {
    private val main = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor()
    private var model: Model? = null
    @Volatile private var generation = 0
    private var active = false
    private var recording = false

    internal fun load(): Model {
        model?.let { return it }
        val dir = File(context.filesDir, "cn-022")
        fun copy(path: String, dest: File) {
            val children = context.assets.list(path).orEmpty()
            if (children.isEmpty()) {
                context.assets.open(path).use { input -> dest.outputStream().use { input.copyTo(it) } }
            } else {
                dest.mkdirs()
                children.forEach { copy(path+"/"+it, File(dest,it)) }
            }
        }
        val marker = File(dir, ".ready")
        if (!marker.exists()) {
            copy("cn",dir)
            marker.createNewFile()
        }
        return Model(dir.path).also { model = it }
    }

    @SuppressLint("MissingPermission")
    fun enable(on: Boolean, cloud: Boolean=false) {
        if (active == on && recording == cloud) return
        recording = cloud
        active = on
        val session = ++generation
        ready(false)
        if (!on) return
        worker.execute {
            try {
                Recognizer(load(), 16000f).use { recognizer ->
                    if (generation != session) return@execute
                    val input = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION,16000,
                        AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
                        maxOf(16000, AudioRecord.getMinBufferSize(16000,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT)))
                    try {
                        input.startRecording()
                        check(input.recordingState == AudioRecord.RECORDSTATE_RECORDING)
                        main.post { if(generation==session) ready(true) }
                        val buffer = ByteArray(3200)
                        val audio = if(cloud) ByteArrayOutputStream() else null
                        var previous = ""
                        while (session == generation) {
                            val n = input.read(buffer,0,buffer.size)
                            check(n>0)
                            audio?.write(buffer,0,minOf(n,800000-audio.size()))
                            val done = recognizer.acceptWaveForm(buffer,n)
                            if (audio!=null && (done || audio.size() >= 800000)) {
                                val pcm=audio.toByteArray()
                                main.post { if (generation==session) segment(pcm) }
                                break
                            }
                            val text = if(done) JSONObject(recognizer.result).optString("text")
                                       else JSONObject(recognizer.partialResult).optString("partial")
                            if (text.isNotBlank() && (done || previous != text)) {
                                main.post { if(session == generation) event(text.replace(" ",""), done) }
                            }
                            previous = if(done) "" else text
                        }
                    } finally { input.release() }
                }
            } catch (failure: Throwable) {
                Log.e("Mochi","Voice unavailable",failure)
                main.post { if(session == generation) { active=false; ready(false); error() } }
            }
        }
    }

    fun dispose() {
        enable(false)
        worker.execute { model?.close() }
        worker.shutdown()
    }
}
