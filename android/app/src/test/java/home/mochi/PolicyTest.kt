package home.mochi
import org.junit.Assert.*
import org.junit.Test

class PolicyTest {
    @Test fun wakeOnlyOnPrefix() {
        assertNull(wakeCommand("她说你好小墨"))
        assertEquals("", wakeCommand("你好，小墨！"))
        assertEquals("鱼缸几度", wakeCommand("你好小莫，鱼缸几度"))
    }
    @Test fun sleepOnlyAfterSilence() {
        assertFalse(shouldSleep(14999, Phase.Listening))
        assertTrue(shouldSleep(15000, Phase.Listening))
        assertFalse(shouldSleep(60000, Phase.Thinking))
    }
    @Test fun rejectUnsafeAddresses() {
        assertNull(serverUrl("http://box:18792"))
        assertNull(serverUrl("a@b:443"))
        assertNull(serverUrl("box:443/path"))
        assertEquals("https://box.local:18792",serverUrl(" box.local "))
        assertEquals("https://10.0.2.2:9000",serverUrl("10.0.2.2:9000"))
    }
}
