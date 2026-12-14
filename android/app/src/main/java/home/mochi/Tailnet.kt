package home.mochi

/** The native component is only loaded after opt-in. No system VPN or routing changes. */
object Tailnet {
    init { System.loadLibrary("mochinet") }
    external fun route(dir: String, destination: String): String
}
