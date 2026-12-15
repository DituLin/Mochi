package home.mochi

import android.annotation.SuppressLint
import android.content.Context
import android.media.*
import android.os.Handler
import android.os.Looper
import android.util.Log
import com.k2fsa.sherpa.onnx.*
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.Executors

private const val RATE = 16000
private const val BLOCK = 512
private const val MAX = RATE * 25

internal class SpeechModels(private val context: Context) {
    val kws by lazy {
        KeywordSpotter(context.assets, KeywordSpotterConfig(
            modelConfig=OnlineModelConfig(
                transducer=OnlineTransducerModelConfig(encoder="voice/encoder.onnx",
                    decoder="voice/decoder.onnx",joiner="voice/joiner.onnx"),
                tokens="voice/kws.txt",numThreads=2,modelType="zipformer2"),
            keywordsFile="voice/keywords.txt",keywordsThreshold=.23f,numTrailingBlanks=1))
    }
    val vad by lazy {
        Vad(context.assets,VadModelConfig(sileroVadModelConfig=SileroVadModelConfig(
            model="voice/silero.onnx",minSilenceDuration=.64f,minSpeechDuration=.16f,
            threshold=.45f,windowSize=BLOCK,maxSpeechDuration=25f)))
    }
    private val offline = lazy {
        OfflineRecognizer(context.assets,OfflineRecognizerConfig(modelConfig=OfflineModelConfig(
            senseVoice=OfflineSenseVoiceModelConfig(model="voice/sense.onnx",language="auto",
                useInverseTextNormalization=true),tokens="voice/sense.txt",numThreads=3)))
    }
    @Synchronized fun recognize(pcm:ByteArray):String {
        val samples=FloatArray(pcm.size/2)
        val data=ByteBuffer.wrap(pcm).order(ByteOrder.LITTLE_ENDIAN)
        for(i in samples.indices) samples[i]=data.short/32768f
        val model=offline.value
        val stream=model.createStream()
        try {
            stream.acceptWaveform(samples,RATE)
            model.decode(stream)
            return model.getResult(stream).text.trim()
        } finally { stream.release() }
    }
    @Synchronized fun release() {
        if(offline.isInitialized()) offline.value.release()
        if(kwsLoaded) kws.release()
        if(vadLoaded) vad.release()
    }
    private var kwsLoaded=false
    private var vadLoaded=false
    fun start(manual:Boolean):Capture {
        vad.reset()
        vad.clear()
        vadLoaded=true
        val stream=if(manual) null else kws.createStream().also { kwsLoaded=true }
        return Capture(this,stream)
    }
}

/** Keep a short tail in RAM. Detection can arrive several frames into the command. */
internal class Capture(private val models:SpeechModels,private var stream:OnlineStream?) {
    private val tail=ArrayDeque<FloatArray>()
    private var frames=0L
    private val pcm=ByteBuffer.allocate(MAX*2).order(ByteOrder.LITTLE_ENDIAN)
    val listening get() = stream==null
    fun close() { stream?.release(); stream=null; tail.clear() }
    fun feed(block:FloatArray):ByteArray? {
        val s=stream
        if(s!=null) {
            frames+=block.size
            tail.addLast(block)
            if(tail.size>14) tail.removeFirst()
            s.acceptWaveform(block,RATE)
            while(models.kws.isReady(s)) {
                models.kws.decode(s)
                val hit=models.kws.getResult(s)
                if(hit.keyword.isEmpty()) continue
                val end=hit.timestamps.lastOrNull() ?: continue
                val keep=((frames-(end*RATE).toLong())/BLOCK).coerceIn(0,tail.size.toLong()).toInt()
                tail.takeLast(keep).forEach { record(it) }
                close()
                break
            }
            return null
        }
        return record(block)
    }
    private fun record(block:FloatArray):ByteArray? {
        models.vad.acceptWaveform(block)
        for(x in block) if(pcm.hasRemaining()) pcm.putShort((x*32768).toInt().coerceIn(-32768,32767).toShort())
        if(models.vad.empty() && pcm.hasRemaining()) return null
        if(models.vad.empty() && !models.vad.isSpeechDetected()) return byteArrayOf()
        return pcm.array().copyOf(pcm.position())
    }
}

class Voice(context: Context, private val woken:()->Unit, private val ready:(Boolean)->Unit,
            private val error:()->Unit,private val segment:(ByteArray)->Unit) {
    private val main=Handler(Looper.getMainLooper())
    private val worker=Executors.newSingleThreadExecutor()
    private val models=SpeechModels(context.applicationContext)
    @Volatile private var generation=0
    private var active=false
    private var manual=false
    suspend fun offline(pcm:ByteArray)=kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.Default) {
        models.recognize(pcm)
    }

    @SuppressLint("MissingPermission")
    fun enable(on:Boolean, direct:Boolean=false) {
        if(active==on && (!on || manual==direct)) return
        manual=direct
        active=on
        val session=++generation
        ready(false)
        if(!on) return
        worker.execute {
            try {
                if(session!=generation) return@execute
                val capture=models.start(direct)
                try {
                    if(session!=generation) return@execute
                    val input=AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION,RATE,
                        AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT,
                        maxOf(RATE,AudioRecord.getMinBufferSize(RATE,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT)))
                    try {
                        input.startRecording()
                        check(input.recordingState==AudioRecord.RECORDSTATE_RECORDING)
                        main.post { if(session==generation) ready(true) }
                        val buf=ShortArray(BLOCK)
                        while(session==generation) {
                            check(input.read(buf,0,BLOCK)==BLOCK)
                            val before=capture.listening
                            val pcm=capture.feed(FloatArray(BLOCK){ buf[it]/32768f })
                            if(!before && capture.listening) main.post {
                                if(session==generation) { manual=true; woken() }
                            }
                            if(pcm!=null) {
                                main.post { if(session==generation) segment(pcm) }
                                break
                            }
                        }
                    } finally { input.release() }
                } finally { capture.close() }
            } catch(failure:Throwable) {
                Log.e("Mochi","Voice unavailable",failure)
                main.post { if(session==generation) { active=false; ready(false); error() } }
            }
        }
    }
    fun dispose() {
        enable(false)
        worker.execute { models.release() }
        worker.shutdown()
    }
}
