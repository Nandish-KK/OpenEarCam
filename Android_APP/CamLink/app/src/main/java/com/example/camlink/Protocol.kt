package com.example.camlink

import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.atan2
import kotlin.math.hypot
import kotlin.math.sqrt

object Protocol {

    const val CMD_GET_BRIGHTNESS: Int = 0x15
    const val CMD_SET_BRIGHTNESS: Int = 0x16

    fun hexToBytes(s: String): ByteArray? {
        val c = s.filter { !it.isWhitespace() }
        if (c.isEmpty() || c.length % 2 != 0) return null
        val out = ByteArray(c.length / 2)
        for (i in out.indices) {
            val hi = Character.digit(c[2 * i], 16)
            val lo = Character.digit(c[2 * i + 1], 16)
            if (hi < 0 || lo < 0) return null
            out[i] = ((hi shl 4) or lo).toByte()
        }
        return out
    }

    fun u8(b: ByteArray, i: Int): Int = b[i].toInt() and 0xff
    fun le16(b: ByteArray, i: Int): Int = u8(b, i) or (u8(b, i + 1) shl 8)

    private fun s10(v: Int): Int = if (v >= 512) v - 1024 else v

    /**
     * Builds the 24-byte UDP control packet (port 50000).
     * Note from firmware disassembly (0x18012406):
     *   If saveToFlash == true, bytes 16..23 carry the token (triggers syscfg flash save).
     *   If saveToFlash == false, bytes 16..19 are 0x00000000 (updates RAM + GPIO only, skips flash).
     */
    fun buildControlPacket(cmd: Int, param: Int = 0, saveToFlash: Boolean = true): ByteArray {
        val buf = ByteBuffer.allocate(24).order(ByteOrder.LITTLE_ENDIAN)
        buf.put(0x99.toByte())
        buf.put(0x99.toByte())
        buf.put(cmd.toByte())
        buf.put(byteArrayOf(0x10, 0xD4.toByte(), 0x04, 0x00, 0x00))
        buf.putInt(param)
        buf.putInt(0)
        if (saveToFlash) {
            buf.put(
                byteArrayOf(
                    0xE2.toByte(), 0xB8.toByte(), 0x17, 0xC9.toByte(),
                    0x65, 0x21, 0x63, 0x72
                )
            )
        } else {
            buf.put(ByteArray(8))
        }
        return buf.array()
    }

    data class Imu(val x: Int, val y: Int, val z: Int) {
        val gForce: Float get() = (sqrt((x * x + y * y + z * z).toDouble()) / 256.0).toFloat()
        val tiltDeg: Float
            get() = Math.toDegrees(atan2(z.toDouble(), hypot(x.toDouble(), y.toDouble()))).toFloat()
    }

    fun decodeImu(p: ByteArray): Imu {
        val w = u8(p, 16) or (u8(p, 17) shl 8) or (u8(p, 18) shl 16) or (u8(p, 19) shl 24)
        return Imu(s10(w and 0x3ff), s10((w shr 10) and 0x3ff), s10((w shr 20) and 0x3ff))
    }

    data class Status(val mv: Int, val pct: Int, val tempRaw: Int, val flag10: Int)

    fun decodeStatus(d: ByteArray, len: Int): Status? {
        if (len < 25 || u8(d, 0) != 0x99 || u8(d, 1) != 0x99) return null
        return Status(le16(d, 8), u8(d, 16), u8(d, 24), u8(d, 10))
    }

    fun extractJson(d: ByteArray, len: Int): String? {
        var i = 0
        while (i < len && d[i] != '{'.code.toByte()) i++
        if (i >= len) return null
        var j = len
        while (j > i && d[j - 1] == 0.toByte()) j--
        return String(d, i, j - i, Charsets.UTF_8)
    }
}

class FrameAssembler {

    class Frame(val jpeg: ByteArray, val imu: Protocol.Imu, val fid: Int)

    var ok = 0L; private set
    var bad = 0L; private set
    var lost = 0L; private set

    private val parts = arrayOfNulls<ByteArray>(MAX_PARTS)
    private var count = 0
    private var maxSeq = -1
    private var cur = -1
    private var open = false
    private var lastFid = -1
    private var imu = Protocol.Imu(0, 0, 0)

    fun feed(p: ByteArray, len: Int): Frame? {
        if (len < 24 || Protocol.u8(p, 0) != 0x66) return null
        val flag = Protocol.u8(p, 1)
        val fid = Protocol.u8(p, 3)
        val seq = Protocol.le16(p, 12)
        val plen = Protocol.le16(p, 14)
        var out: Frame? = null

        if (seq == 0) {
            if (open) out = finish()
            if (lastFid >= 0) {
                val gap = (fid - lastFid) and 0xff
                if (gap > 1) lost += (gap - 1).toLong()
            }
            lastFid = fid
            java.util.Arrays.fill(parts, null)
            count = 0
            maxSeq = -1
            cur = fid
            open = true
            imu = Protocol.decodeImu(p)
        }

        if (open && fid == cur && seq < MAX_PARTS && parts[seq] == null) {
            parts[seq] = p.copyOfRange(24, minOf(len, 24 + plen))
            count++
            if (seq > maxSeq) maxSeq = seq
            if (flag == 2 && out == null && count == maxSeq + 1) out = finish()
        }
        return out
    }

    private fun finish(): Frame? {
        open = false
        if (maxSeq < 0 || count != maxSeq + 1) {
            bad++
            return null
        }
        var total = 0
        for (i in 0..maxSeq) total += parts[i]!!.size
        val buf = ByteArray(total)
        var o = 0
        for (i in 0..maxSeq) {
            val q = parts[i]!!
            System.arraycopy(q, 0, buf, o, q.size)
            o += q.size
        }
        var end = -1
        var k = total - 2
        while (k >= 0) {
            if (buf[k] == 0xFF.toByte() && buf[k + 1] == 0xD9.toByte()) {
                end = k + 2
                break
            }
            k--
        }
        if (end < 0 || total < 4 || buf[0] != 0xFF.toByte() || buf[1] != 0xD8.toByte()) {
            bad++
            return null
        }
        ok++
        return Frame(if (end == total) buf else buf.copyOf(end), imu, cur)
    }

    private companion object {
        const val MAX_PARTS = 128
    }
}

class RollFilter(private val alpha: Float = 0.3f) {
    private var sx = 0f
    private var sy = 1f

    fun update(x: Int, y: Int): Float {
        val n = hypot(x.toFloat(), y.toFloat())
        if (n > 100f) {
            sx += alpha * (x / n - sx)
            sy += alpha * (y / n - sy)
        }
        return Math.toDegrees(atan2(sx.toDouble(), sy.toDouble())).toFloat()
    }
}