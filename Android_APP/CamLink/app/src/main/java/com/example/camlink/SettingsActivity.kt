package com.example.camlink

import android.app.Activity
import android.app.AlertDialog
import android.os.Bundle
import android.text.InputType
import android.view.ViewGroup
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import kotlin.concurrent.thread

class SettingsActivity : Activity() {

    private lateinit var ip: EditText
    private lateinit var ctrlPort: EditText
    private lateinit var videoPort: EditText
    private lateinit var statusHex: EditText
    private lateinit var infoHex: EditText
    private lateinit var startHex: EditText
    private lateinit var keepalive: EditText
    private lateinit var invert: CheckBox
    private lateinit var ledCheck: CheckBox
    private var initialLedOn: Boolean = true

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        title = "Camera settings"
        val c = Prefs.loadConfig(this)
        initialLedOn = c.ledOn

        val pad = (16 * resources.displayMetrics.density).toInt()
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad)
        }
        val scroll = ScrollView(this)
        scroll.addView(col)
        setContentView(scroll)

        fun label(t: String) {
            col.addView(TextView(this).apply { text = t; setPadding(0, pad / 2, 0, 0) })
        }
        fun field(t: String, value: String, type: Int): EditText {
            label(t)
            val e = EditText(this)
            e.setText(value)
            e.inputType = type
            col.addView(e, ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
            return e
        }

        val hexType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS or
                InputType.TYPE_TEXT_FLAG_MULTI_LINE

        ip = field("Camera IP address", c.ip, InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS)
        ctrlPort = field("Control / status port (UDP)", c.controlPort.toString(), InputType.TYPE_CLASS_NUMBER)
        videoPort = field("Video port (UDP)", c.videoPort.toString(), InputType.TYPE_CLASS_NUMBER)
        keepalive = field("Keep-alive interval (ms)", c.keepaliveMs.toString(), InputType.TYPE_CLASS_NUMBER)
        statusHex = field("Status request packet (hex)", c.statusHex, hexType)
        infoHex = field("Info request packet (hex)", c.infoHex, hexType)
        startHex = field("Video start packet (hex)", c.startHex, hexType)

        invert = CheckBox(this).apply { text = "Invert gyro rotation"; isChecked = c.invertRoll }
        col.addView(invert)

        ledCheck = CheckBox(this).apply {
            text = "Camera LED Illumination (ON / OFF)"
            isChecked = c.ledOn
        }
        col.addView(ledCheck)

        col.addView(TextView(this).apply {
            text = "Note: Changing the Camera LED state writes to the device's SPI flash. " +
                    "Please power-cycle (reboot) the camera after changing the LED state to prevent video buffer artifacts."
            textSize = 12f
            setPadding(0, pad / 2, 0, pad)
        })

        col.addView(Button(this).apply {
            text = "Save"
            setOnClickListener { save() }
        })
        col.addView(Button(this).apply {
            text = "Reset fields to defaults"
            setOnClickListener {
                val d = Config()
                ip.setText(d.ip)
                ctrlPort.setText(d.controlPort.toString())
                videoPort.setText(d.videoPort.toString())
                keepalive.setText(d.keepaliveMs.toString())
                statusHex.setText(d.statusHex)
                infoHex.setText(d.infoHex)
                startHex.setText(d.startHex)
                invert.isChecked = false
                ledCheck.isChecked = true
            }
        })
    }

    private fun port(e: EditText): Int? {
        val v = e.text.toString().trim().toIntOrNull()
        if (v == null || v !in 1..65535) {
            e.error = "1-65535"
            return null
        }
        return v
    }

    private fun hex(e: EditText): String? {
        val s = e.text.toString().trim()
        if (Protocol.hexToBytes(s) == null) {
            e.error = "even number of hex digits"
            return null
        }
        return s
    }

    private fun sendLedStateToCamera(targetIp: String, targetPort: Int, turnOn: Boolean) {
        thread(isDaemon = true, name = "cam-led-cfg") {
            try {
                DatagramSocket().use { sock ->
                    val addr = InetAddress.getByName(targetIp)
                    val level = if (turnOn) 100 else 0
                    val pkt = Protocol.buildControlPacket(Protocol.CMD_SET_BRIGHTNESS, level, saveToFlash = true)
                    sock.send(DatagramPacket(pkt, pkt.size, addr, targetPort))
                }
            } catch (_: Exception) { }
        }
    }

    private fun save() {
        val addr = ip.text.toString().trim()
        if (addr.isEmpty()) { ip.error = "required"; return }
        val cp = port(ctrlPort) ?: return
        val vp = port(videoPort) ?: return
        val ka = keepalive.text.toString().trim().toIntOrNull()
        if (ka == null || ka < 100 || ka > 5000) { keepalive.error = "100-5000"; return }
        val sh = hex(statusHex) ?: return
        val ih = hex(infoHex) ?: return
        val vh = hex(startHex) ?: return
        val newLedOn = ledCheck.isChecked

        Prefs.saveConfig(this, Config(addr, cp, vp, sh, ih, vh, ka, invert.isChecked, newLedOn))

        if (newLedOn != initialLedOn) {
            sendLedStateToCamera(addr, cp, newLedOn)
            AlertDialog.Builder(this)
                .setTitle("Reboot Camera Required")
                .setMessage(
                    "The LED setting (${if (newLedOn) "ON" else "OFF"}) has been sent and saved to the camera's flash.\n\n" +
                            "Please power-cycle (turn off and on) the camera now so the video buffer re-syncs cleanly without split lines."
                )
                .setCancelable(false)
                .setPositiveButton("OK") { _, _ -> finish() }
                .show()
        } else {
            Toast.makeText(this, "Saved", Toast.LENGTH_SHORT).show()
            finish()
        }
    }
}