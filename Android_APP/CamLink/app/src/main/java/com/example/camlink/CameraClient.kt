package com.example.camlink

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Network
import org.json.JSONObject
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.SocketTimeoutException
import kotlin.concurrent.thread

class CameraClient(
    private val cfg: Config,
    private val network: Network?,
    private val onFrame: (Bitmap, ByteArray, Float) -> Unit
) {

    data class Snapshot(
        val status: Protocol.Status?,
        val statusAgeMs: Long,
        val info: Map<String, String>,
        val imu: Protocol.Imu?,
        val rollDeg: Float,
        val frames: Long,
        val bytes: Long,
        val ok: Long,
        val bad: Long,
        val lost: Long,
        val rttMs: Float,
        val width: Int,
        val height: Int,
        val note: String
    )

    @Volatile private var running = false
    @Volatile private var videoSock: DatagramSocket? = null
    @Volatile private var ctrlSock: DatagramSocket? = null

    @Volatile private var status: Protocol.Status? = null
    @Volatile private var statusAt = 0L
    @Volatile private var info: Map<String, String> = emptyMap()
    @Volatile private var imu: Protocol.Imu? = null
    @Volatile private var roll = 0f
    @Volatile private var frames = 0L
    @Volatile private var bytes = 0L
    @Volatile private var ok = 0L
    @Volatile private var bad = 0L
    @Volatile private var lost = 0L
    @Volatile private var rtt = -1f
    @Volatile private var width = 0
    @Volatile private var height = 0
    @Volatile private var note = ""

    fun start() {
        if (running) return
        running = true
        try {
            videoSock = newSocket()
            ctrlSock = newSocket()
        } catch (e: Exception) {
            note = "socket error: ${e.message}"
            stop()
            return
        }
        thread(isDaemon = true, name = "cam-video") { videoLoop() }
        thread(isDaemon = true, name = "cam-ctrl") { ctrlLoop() }
    }

    fun stop() {
        running = false
        try { videoSock?.close() } catch (e: Exception) { }
        try { ctrlSock?.close() } catch (e: Exception) { }
    }

    /**
     * Toggles the camera LED in RAM + GPIO only (saveToFlash = false).
     * Sets bytes 16..19 to 0x00000000 so firmware branch 0x18012408 skips syscfg flash write,
     * preventing XIP bus stalls and DVP video frame splitting!
     */
    fun setLedRamOnly(turnOn: Boolean) {
        val sock = ctrlSock ?: return
        val addr = try { InetAddress.getByName(cfg.ip) } catch (e: Exception) { return }
        val level = if (turnOn) 100 else 0
        val pkt = Protocol.buildControlPacket(
            cmd = Protocol.CMD_SET_BRIGHTNESS,
            param = level,
            saveToFlash = false
        )
        thread(isDaemon = true, name = "cam-led-ram") {
            send(sock, pkt, addr, cfg.controlPort)
        }
    }

    fun snapshot(): Snapshot {
        val now = System.currentTimeMillis()
        return Snapshot(
            status, if (statusAt == 0L) -1L else now - statusAt, info, imu, roll,
            frames, bytes, ok, bad, lost, rtt, width, height, note
        )
    }

    private fun newSocket(): DatagramSocket {
        val s = DatagramSocket()
        try {
            s.receiveBufferSize = 1 shl 20
            s.soTimeout = 200
            network?.bindSocket(s)
        } catch (e: Exception) {
            s.close()
            throw e
        }
        return s
    }

    private fun send(sock: DatagramSocket, data: ByteArray, addr: InetAddress, port: Int) {
        try {
            sock.send(DatagramPacket(data, data.size, addr, port))
        } catch (e: Exception) {
            if (running) note = "send failed: ${e.message}"
        }
    }

    private fun videoLoop() {
        val sock = videoSock ?: return
        val start = Protocol.hexToBytes(cfg.startHex)
        if (start == null) { note = "invalid start packet in settings"; return }
        val addr = try { InetAddress.getByName(cfg.ip) } catch (e: Exception) { note = "bad IP address"; return }

        val buf = ByteArray(4096)
        val pkt = DatagramPacket(buf, buf.size)
        val asm = FrameAssembler()
        val rollFilter = RollFilter()
        var lastStart = 0L

        while (running) {
            val now = System.currentTimeMillis()
            if (now - lastStart >= cfg.keepaliveMs) {
                send(sock, start, addr, cfg.videoPort)
                lastStart = now
            }
            try {
                pkt.length = buf.size
                sock.receive(pkt)
            } catch (e: SocketTimeoutException) {
                continue
            } catch (e: Exception) {
                if (running) note = "video socket: ${e.message}"
                break
            }
            bytes += pkt.length
            val f = asm.feed(buf, pkt.length)
            ok = asm.ok; bad = asm.bad; lost = asm.lost
            if (f != null) {
                val bmp = BitmapFactory.decodeByteArray(f.jpeg, 0, f.jpeg.size) ?: continue
                imu = f.imu
                roll = rollFilter.update(f.imu.x, f.imu.y)
                width = bmp.width
                height = bmp.height
                frames++
                note = ""
                onFrame(bmp, f.jpeg, roll)
            }
        }
    }

    private fun ctrlLoop() {
        val sock = ctrlSock ?: return
        val statusReq = Protocol.hexToBytes(cfg.statusHex)
        val infoReq = Protocol.hexToBytes(cfg.infoHex)
        if (statusReq == null || infoReq == null) { note = "invalid status/info packet in settings"; return }
        val addr = try { InetAddress.getByName(cfg.ip) } catch (e: Exception) { return }
        val statusCmd = if (statusReq.size > 2) Protocol.u8(statusReq, 2) else -1
        val infoCmd = if (infoReq.size > 2) Protocol.u8(infoReq, 2) else -1

        val buf = ByteArray(4096)
        val pkt = DatagramPacket(buf, buf.size)
        var lastInfo = 0L

        while (running) {
            val t0 = System.currentTimeMillis()
            val sentNs = System.nanoTime()
            send(sock, statusReq, addr, cfg.controlPort)
            if (t0 - lastInfo >= 2000) {
                send(sock, infoReq, addr, cfg.controlPort)
                lastInfo = t0
            }
            val end = t0 + 500
            while (running) {
                val left = end - System.currentTimeMillis()
                if (left <= 0) break
                try {
                    sock.soTimeout = left.toInt().coerceAtLeast(10)
                    pkt.length = buf.size
                    sock.receive(pkt)
                } catch (e: SocketTimeoutException) {
                    break
                } catch (e: Exception) {
                    if (running) note = "control socket: ${e.message}"
                    return
                }
                val len = pkt.length
                if (len < 3 || Protocol.u8(buf, 0) != 0x99 || Protocol.u8(buf, 1) != 0x99) continue
                val cmd = Protocol.u8(buf, 2)
                if (cmd == statusCmd) {
                    val s = Protocol.decodeStatus(buf, len)
                    if (s != null) {
                        status = s
                        statusAt = System.currentTimeMillis()
                        rtt = (System.nanoTime() - sentNs) / 1_000_000f
                    }
                } else if (cmd == infoCmd) {
                    parseInfo(buf, len)
                }
            }
        }
    }

    private fun parseInfo(d: ByteArray, len: Int) {
        val json = Protocol.extractJson(d, len) ?: return
        try {
            val o = JSONObject(json)
            val m = LinkedHashMap<String, String>()
            for (k in listOf("brand", "model", "soc", "hardware", "firmware", "fw_date", "mac")) {
                if (o.has(k)) m[k] = o.optString(k)
            }
            info = m
        } catch (e: Exception) {
        }
    }
}