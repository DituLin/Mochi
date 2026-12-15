package home.mochi

import android.content.Context
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Test
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import java.nio.ByteBuffer
import java.nio.ByteOrder

class OfflineTest {
    private val test=InstrumentationRegistry.getInstrumentation()
    private val models=SpeechModels(test.targetContext)

    private fun sample(name:String,manual:Boolean=false):ByteArray? {
        val wav=test.context.assets.open("$name.wav").use { it.readBytes() }
        val index=(0..wav.size-4).first { String(wav,it,4)=="data" }
        val size=ByteBuffer.wrap(wav,index+4,4).order(ByteOrder.LITTLE_ENDIAN).int
        val data=ByteBuffer.wrap(wav,index+8,size).order(ByteOrder.LITTLE_ENDIAN)
        val capture=models.start(manual)
        try {
            repeat(size/1024+60) {
                capture.feed(FloatArray(512){ if(data.remaining()>=2) data.short/32768f else 0f })?.let { return it }
            }
            assertEquals(name,name!="noise",capture.listening)
            return null
        } finally { capture.close() }
    }

    @Test fun keywordVadAndPhone() {
        try {
            for(name in listOf("noise","wake","double","english")) assertNull(name,sample(name))
            val room=models.recognize(requireNotNull(sample("room",true)))
            assertTrue(room,room.contains("鱼缸"))
            val text=models.recognize(requireNotNull(sample("negative")))
            assertTrue(text,text.contains("不要播放"))
            val song=models.recognize(requireNotNull(sample("song")))
            assertTrue(song,song.contains("播放"))
        } finally { models.release() }
    }

    @Test fun pairedLocalTranscription() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("localAsr")=="yes")
        try {
            val bridge=Bridge(test.targetContext.getSharedPreferences("mochi",Context.MODE_PRIVATE))
            bridge.history()
            assertTrue(bridge.localAvailable)
            for(name in listOf("song","negative","milk")) {
                val data=requireNotNull(sample(name,name=="milk"))
                val text=bridge.transcribe(data,Asr.MAC)
                assertTrue(text,when(name) {
                    "song" -> text.contains("播放") && text.contains("BINGO",true)
                    "negative" -> text.contains("不要播放音乐")
                    else -> text.contains("一百一十") || text.contains("110")
                })
            }
        } finally { models.release() }
    }
}
