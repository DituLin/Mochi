package home.mochi

import android.content.Intent
import android.os.SystemClock
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.Assert.*

/** Explicitly opt-in. Uses a paired test household and performs only an aquarium read. */
class ConversationTest {
    @Test fun wakeReadSpeakFollowUp() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("household")=="yes")
        val test=InstrumentationRegistry.getInstrumentation()
        val ctx=test.targetContext
        test.uiAutomation.grantRuntimePermission(ctx.packageName,android.Manifest.permission.RECORD_AUDIO)
        val a=test.startActivitySync(Intent(ctx,MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) as MainActivity
        fun await(message: String, condition:()->Boolean) {
            val deadline=SystemClock.elapsedRealtime()+20000
            while(SystemClock.elapsedRealtime()<deadline) {
                var ok=false
                test.runOnMainSync { ok=condition() }
                if(ok) return
                SystemClock.sleep(100)
            }
            fail(message+" / "+a.phase+" / "+a.error)
        }
        try {
            await("connect") { a.online }
            test.runOnMainSync { a.wake=true; a.sound=true; a.engine=Asr.PHONE; a.save() }
            await("start mic") { a.listening }
            test.runOnMainSync { a.heard("你好小莫",true) }
            await("wake") { a.phase==Phase.Listening }
            test.runOnMainSync { a.heard("鱼缸温度",true) }
            await("reply") { a.phase==Phase.Speaking && "鱼缸" in a.caption }
            await("follow-up") { a.phase==Phase.Listening && a.listening }
            assertTrue(a.messages.last().text.contains("温度"))
        } finally {
            test.runOnMainSync { a.muteMic(); a.finish() }
        }
    }
}
