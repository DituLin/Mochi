package home.mochi

import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Test
import org.junit.Assert.*
import org.vosk.Recognizer
import java.nio.ByteBuffer
import java.nio.ByteOrder
import org.json.JSONObject

class OfflineTest {
    @Test fun recognition() {
        val test=InstrumentationRegistry.getInstrumentation()
        val voice=Voice(test.targetContext,{_,_->},{},{})
        try {
            val model=voice.load()
            val replies=listOf("wake","room","noise").map { name ->
                val wav=test.context.assets.open(name+".wav").use { it.readBytes() }
                val index=(0..wav.size-4).first { String(wav,it,4)=="data" }
                val size=ByteBuffer.wrap(wav,index+4,4).order(ByteOrder.LITTLE_ENDIAN).int
                val pcm=wav.copyOfRange(index+8,index+8+size)
                Recognizer(model,16000f).use { recognizer ->
                    recognizer.acceptWaveForm(pcm,pcm.size)
                    JSONObject(recognizer.finalResult).getString("text").replace(" ","")
                }
            }
            android.util.Log.i("MochiTest",replies.toString())
            assertNotNull(replies.toString(),wakeCommand(replies[0]))
            assertTrue(replies.toString(),replies[1].isNotBlank())
            assertNull(wakeCommand(replies[2]))
        } finally { voice.dispose() }
    }
}
