package home.mochi

import org.junit.Assert.assertEquals
import org.junit.Test

class TailnetTest {
    @Test fun jniLoadsWithoutJoining() {
        assertEquals("invalid",Tailnet.route("","127.0.0.1:18792"))
        assertEquals("off",Tailnet.route("",""))
    }
}
