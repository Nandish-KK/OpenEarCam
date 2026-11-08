package com.example.camlink

import android.content.Context

/** Everything that can differ between camera units lives here and is editable in Settings. */
data class Config(
    val ip: String = DEF_IP,
    val controlPort: Int = DEF_CONTROL_PORT,
    val videoPort: Int = DEF_VIDEO_PORT,
    val statusHex: String = DEF_STATUS,
    val infoHex: String = DEF_INFO,
    val startHex: String = DEF_START,
    val keepaliveMs: Int = DEF_KEEPALIVE,
    val invertRoll: Boolean = false,
    val ledOn: Boolean = true
) {
    companion object {
        const val DEF_IP = "192.168.0.10"
        const val DEF_CONTROL_PORT = 50000
        const val DEF_VIDEO_PORT = 8032
        val DEF_STATUS = "99991710d404" + "00".repeat(18)
        val DEF_INFO = "99996010d4040000" + "00".repeat(8) + "e2b817c965216372"
        val DEF_START = "999901" + "00".repeat(21)
        const val DEF_KEEPALIVE = 500
    }
}

object Prefs {
    private fun sp(c: Context) = c.getSharedPreferences("camlink", Context.MODE_PRIVATE)

    fun loadConfig(c: Context): Config {
        val p = sp(c)
        return Config(
            ip = p.getString("ip", Config.DEF_IP) ?: Config.DEF_IP,
            controlPort = p.getInt("controlPort", Config.DEF_CONTROL_PORT),
            videoPort = p.getInt("videoPort", Config.DEF_VIDEO_PORT),
            statusHex = p.getString("statusHex", Config.DEF_STATUS) ?: Config.DEF_STATUS,
            infoHex = p.getString("infoHex", Config.DEF_INFO) ?: Config.DEF_INFO,
            startHex = p.getString("startHex", Config.DEF_START) ?: Config.DEF_START,
            keepaliveMs = p.getInt("keepaliveMs", Config.DEF_KEEPALIVE),
            invertRoll = p.getBoolean("invertRoll", false),
            ledOn = p.getBoolean("ledOn", true)
        )
    }

    fun saveConfig(c: Context, cfg: Config) {
        sp(c).edit()
            .putString("ip", cfg.ip)
            .putInt("controlPort", cfg.controlPort)
            .putInt("videoPort", cfg.videoPort)
            .putString("statusHex", cfg.statusHex)
            .putString("infoHex", cfg.infoHex)
            .putString("startHex", cfg.startHex)
            .putInt("keepaliveMs", cfg.keepaliveMs)
            .putBoolean("invertRoll", cfg.invertRoll)
            .putBoolean("ledOn", cfg.ledOn)
            .apply()
    }

    fun getBool(c: Context, key: String, def: Boolean): Boolean = sp(c).getBoolean(key, def)
    fun setBool(c: Context, key: String, v: Boolean) = sp(c).edit().putBoolean(key, v).apply()
}