package com.example.camlink

import android.app.Activity
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Typeface
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaFormat
import android.media.MediaMuxer
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.wifi.WifiManager
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.MediaStore
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

class MainActivity : Activity() {

    private lateinit var video: VideoView
    private lateinit var tele: TextView
    private lateinit var btnLed: Button
    private lateinit var btnGyro: Button
    private lateinit var btnShape: Button
    private lateinit var btnTele: Button
    private lateinit var btnPhoto: Button
    private lateinit var btnRec: Button

    private val ui = Handler(Looper.getMainLooper())
    private lateinit var cm: ConnectivityManager
    private var netCb: ConnectivityManager.NetworkCallback? = null
    private var network: Network? = null
    private var client: CameraClient? = null
    private var cfg = Config()
    private var statusLine = "Starting..."

    private var ledLive = true
    private var gyro = true
    private var circle = false
    private var showTele = true

    private var lastTick = 0L
    private var lastBytes = 0L
    private var lastFrames = 0L
    private var noFrameTicks = 0

    @Volatile private var latestJpeg: ByteArray? = null
    @Volatile private var recorder: NativeMp4Recorder? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        cm = getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager

        val match = ViewGroup.LayoutParams.MATCH_PARENT
        val wrap = ViewGroup.LayoutParams.WRAP_CONTENT

        val root = FrameLayout(this)
        root.setBackgroundColor(Color.BLACK)

        video = VideoView(this)
        root.addView(video, FrameLayout.LayoutParams(match, match))

        tele = TextView(this).apply {
            typeface = Typeface.MONOSPACE
            textSize = 11f
            setTextColor(Color.WHITE)
            setBackgroundColor(0x88000000.toInt())
            setPadding(dp(8), dp(6), dp(8), dp(6))
        }
        root.addView(tele, FrameLayout.LayoutParams(wrap, wrap, Gravity.TOP or Gravity.START))

        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            setBackgroundColor(0x88000000.toInt())
        }
        fun barButton(label: String, onClick: () -> Unit): Button {
            val b = Button(this)
            b.text = label
            b.textSize = 10f
            b.isAllCaps = false
            b.minimumWidth = 0
            b.minWidth = 0
            b.setPadding(dp(2), dp(8), dp(2), dp(8))
            b.setOnClickListener { onClick() }
            bar.addView(b, LinearLayout.LayoutParams(0, wrap, 1f))
            return b
        }

        btnPhoto = barButton("Photo") { captureNativePhoto() }
        btnRec = barButton("Rec") { toggleVideoRecording() }
        btnLed = barButton("LED:ON") {
            ledLive = !ledLive
            client?.setLedRamOnly(ledLive)
            applyToggles()
        }
        btnGyro = barButton("Gyro") { gyro = !gyro; Prefs.setBool(this, "gyro", gyro); applyToggles() }
        btnShape = barButton("Shape") { circle = !circle; Prefs.setBool(this, "circle", circle); applyToggles() }
        btnTele = barButton("Info") { showTele = !showTele; Prefs.setBool(this, "tele", showTele); applyToggles() }
        barButton("Cfg") { startActivity(Intent(this, SettingsActivity::class.java)) }

        root.addView(bar, FrameLayout.LayoutParams(match, wrap, Gravity.BOTTOM))

        setContentView(root)

        gyro = Prefs.getBool(this, "gyro", true)
        circle = Prefs.getBool(this, "circle", false)
        showTele = Prefs.getBool(this, "tele", true)
        ledLive = Prefs.loadConfig(this).ledOn
        applyToggles()
    }

    override fun onResume() {
        super.onResume()
        cfg = Prefs.loadConfig(this)
        ledLive = cfg.ledOn
        video.invertRotation = cfg.invertRoll
        applyToggles()
        connect()
        lastTick = SystemClock.elapsedRealtime()
        lastBytes = 0L
        lastFrames = 0L
        noFrameTicks = 0
        ui.post(tick)
    }

    override fun onPause() {
        super.onPause()
        stopVideoRecordingIfActive()
        ui.removeCallbacks(tick)
        disconnect()
    }

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

    private fun applyToggles() {
        video.rotateEnabled = gyro
        video.circle = circle
        btnLed.text = if (ledLive) "LED:ON" else "LED:OFF"
        btnLed.setTextColor(if (ledLive) Color.parseColor("#FFD54F") else Color.WHITE)
        btnGyro.setTextColor(if (gyro) Color.parseColor("#FFD54F") else Color.WHITE)
        btnGyro.text = if (gyro) "Gyro:ON" else "Gyro:OFF"
        btnShape.text = if (circle) "Circle" else "Normal"
        btnShape.setTextColor(if (circle) Color.parseColor("#FFD54F") else Color.WHITE)
        showTele
        btnTele.setTextColor(if (showTele) Color.parseColor("#FFD54F") else Color.WHITE)
        btnTele.text = if (showTele) "Info:ON" else "Info:OFF"
        tele.visibility = if (showTele) View.VISIBLE else View.GONE
    }

    // ---- Native Photo & Video Capture -------------------------------------------------------

    private fun captureNativePhoto() {
        val jpegBytes = latestJpeg
        if (jpegBytes == null) {
            Toast.makeText(this, "No camera frame available yet", Toast.LENGTH_SHORT).show()
            return
        }
        thread(isDaemon = true, name = "save-photo") {
            try {
                val ts = SimpleDateFormat("yyyyMMdd_HHmmss_SSS", Locale.US).format(Date())
                val name = "IMG_$ts.jpg"
                val resolver = contentResolver
                val cv = ContentValues().apply {
                    put(MediaStore.Images.Media.DISPLAY_NAME, name)
                    put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg")
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                        put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/CamLink")
                        put(MediaStore.Images.Media.IS_PENDING, 1)
                    }
                }
                val uri = resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, cv)
                    ?: throw IllegalStateException("MediaStore insert failed")
                resolver.openOutputStream(uri)?.use { out ->
                    out.write(jpegBytes)
                }
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    cv.clear()
                    cv.put(MediaStore.Images.Media.IS_PENDING, 0)
                    resolver.update(uri, cv, null, null)
                }
                ui.post {
                    Toast.makeText(this, "Saved photo: Pictures/CamLink/$name", Toast.LENGTH_SHORT).show()
                }
            } catch (e: Exception) {
                ui.post {
                    Toast.makeText(this, "Photo error: ${e.message}", Toast.LENGTH_SHORT).show()
                }
            }
        }
    }

    private fun toggleVideoRecording() {
        val current = recorder
        if (current != null) {
            stopVideoRecordingIfActive()
        } else {
            val s = client?.snapshot()
            val w = if (s != null && s.width > 0) s.width else 640
            val h = if (s != null && s.height > 0) s.height else 480
            val rec = NativeMp4Recorder(applicationContext, w, h) { savedMsg ->
                ui.post {
                    btnRec.text = "Rec"
                    btnRec.setTextColor(Color.WHITE)
                    Toast.makeText(this, savedMsg, Toast.LENGTH_SHORT).show()
                }
            }
            recorder = rec
            rec.start()
            btnRec.text = "●Stop"
            btnRec.setTextColor(Color.parseColor("#FF5252"))
            Toast.makeText(this, "Recording native ${w}x${h} video...", Toast.LENGTH_SHORT).show()
        }
    }

    private fun stopVideoRecordingIfActive() {
        val current = recorder ?: return
        recorder = null
        btnRec.text = "Rec"
        btnRec.setTextColor(Color.WHITE)
        current.stop()
    }

    // ---- networking -------------------------------------------------------------------------

    private fun connect() {
        disconnect()
        statusLine = "Waiting for WiFi...\nJoin the camera's WiFi network."
        video.hint = "Waiting for WiFi..."
        val req = NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
            .build()
        val cb = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(n: Network) {
                ui.post { network = n; startClient() }
            }

            override fun onLost(n: Network) {
                ui.post {
                    if (network == n) {
                        network = null
                        stopClient()
                        statusLine = "WiFi lost"
                        video.hint = "WiFi lost"
                    }
                }
            }
        }
        netCb = cb
        try {
            cm.requestNetwork(req, cb)
        } catch (e: Exception) {
            netCb = null
            statusLine = "Could not request WiFi (${e.message}); using default network"
            startClient()
        }
    }

    private fun disconnect() {
        netCb?.let {
            try { cm.unregisterNetworkCallback(it) } catch (e: Exception) { }
        }
        netCb = null
        network = null
        stopClient()
    }

    private fun startClient() {
        stopClient()
        client = CameraClient(cfg, network) { bmp, jpeg, roll ->
            latestJpeg = jpeg
            recorder?.offerFrame(bmp)
            video.setFrame(bmp, roll)
        }.also { it.start() }
        statusLine = "Connecting to ${cfg.ip} ..."
        video.hint = "Connecting..."
        lastBytes = 0L
        lastFrames = 0L
        noFrameTicks = 0
    }

    private fun stopClient() {
        client?.stop()
        client = null
    }

    // ---- telemetry --------------------------------------------------------------------------

    private val tick = object : Runnable {
        override fun run() {
            updateTelemetry()
            ui.postDelayed(this, 500)
        }
    }

    private fun phoneRssi(): String {
        return try {
            @Suppress("DEPRECATION")
            val wm = applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager
            @Suppress("DEPRECATION")
            val r = wm.connectionInfo?.rssi ?: -127
            if (r <= -127 || r > 0) "n/a" else "$r dBm"
        } catch (e: Exception) {
            "n/a"
        }
    }

    private fun updateTelemetry() {
        val c = client
        if (c == null) {
            tele.text = statusLine
            return
        }
        val s = c.snapshot()
        val now = SystemClock.elapsedRealtime()
        val dt = (now - lastTick).coerceAtLeast(1L)
        val fps = (s.frames - lastFrames) * 1000f / dt
        val kBps = (s.bytes - lastBytes).toFloat() / dt
        lastTick = now
        lastFrames = s.frames
        lastBytes = s.bytes

        if (s.frames == 0L || fps < 0.5f) noFrameTicks++ else noFrameTicks = 0
        video.hint = when {
            s.note.isNotEmpty() -> s.note
            noFrameTicks >= 4 -> "No video. Check IP, ports and WiFi in Settings."
            else -> null
        }

        val sb = StringBuilder()
        val st = s.status
        if (st != null && s.statusAgeMs in 0..3000) {
            sb.append(String.format(Locale.US, "BATT  %d mV  %d%%\n", st.mv, st.pct))
            sb.append(String.format(Locale.US, "TEMP  %d (raw byte)\n", st.tempRaw))
        } else {
            sb.append("BATT  no status reply\n")
        }
        val imu = s.imu
        if (imu != null) {
            sb.append(String.format(Locale.US, "ROLL  %+.1f   TILT %+.1f\n", s.rollDeg, imu.tiltDeg))
            sb.append(String.format(Locale.US, "XYZ   %+d %+d %+d  |g| %.2f\n", imu.x, imu.y, imu.z, imu.gForce))
        }
        sb.append(String.format(Locale.US, "VIDEO %dx%d  %.0f fps  %.0f kB/s\n", s.width, s.height, fps, kBps))
        sb.append(String.format(Locale.US, "FRAMES ok %d  bad %d  lost %d\n", s.ok, s.bad, s.lost))
        sb.append(
            if (s.rttMs >= 0) String.format(Locale.US, "RTT   %.1f ms\n", s.rttMs) else "RTT   --\n"
        )
        sb.append("WIFI  ${phoneRssi()} (phone's view)\n")
        if (st != null) sb.append(String.format(Locale.US, "FLAG10 %d\n", st.flag10))
        if (s.info.isNotEmpty()) {
            sb.append(
                "DEV   ${s.info["brand"] ?: "?"} ${s.info["soc"] ?: ""} fw ${s.info["firmware"] ?: "?"}\n"
            )
        }
        tele.text = sb.toString().trimEnd()
    }
}

class NativeMp4Recorder(
    private val context: Context,
    private val width: Int,
    private val height: Int,
    private val onFinished: (String) -> Unit
) {
    private class TimestampedFrame(val bmp: Bitmap, val ptsUs: Long)

    @Volatile private var recording = false
    private val queue = LinkedBlockingQueue<TimestampedFrame>(30)
    private var startNs = 0L

    fun start() {
        recording = true
        startNs = System.nanoTime()
        thread(isDaemon = true, name = "mp4-encoder") { encodeLoop() }
    }

    fun stop() {
        recording = false
    }

    fun offerFrame(bmp: Bitmap) {
        if (!recording || bmp.width != width || bmp.height != height) return
        val ptsUs = (System.nanoTime() - startNs) / 1000L
        queue.offer(TimestampedFrame(bmp, ptsUs))
    }

    private fun encodeLoop() {
        val tempFile = File(context.cacheDir, "temp_rec_${System.currentTimeMillis()}.mp4")
        var codec: MediaCodec? = null
        var muxer: MediaMuxer? = null
        var muxerStarted = false
        var trackIndex = -1

        try {
            val mime = MediaFormat.MIMETYPE_VIDEO_AVC
            val format = MediaFormat.createVideoFormat(mime, width, height).apply {
                setInteger(
                    MediaFormat.KEY_COLOR_FORMAT,
                    MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible
                )
                setInteger(MediaFormat.KEY_BIT_RATE, 2_500_000)
                setInteger(MediaFormat.KEY_FRAME_RATE, 25)
                setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1)
            }

            codec = MediaCodec.createEncoderByType(mime)
            codec.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
            codec.start()

            muxer = MediaMuxer(tempFile.absolutePath, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
            val bufferInfo = MediaCodec.BufferInfo()
            val argb = IntArray(width * height)
            val yuv = ByteArray(width * height * 3 / 2)

            while (recording || queue.isNotEmpty()) {
                val frame = queue.poll(50, TimeUnit.MILLISECONDS)
                if (frame != null) {
                    val inIdx = codec.dequeueInputBuffer(10_000)
                    if (inIdx >= 0) {
                        val inBuf = codec.getInputBuffer(inIdx)
                        if (inBuf != null) {
                            inBuf.clear()
                            bitmapToNv12(frame.bmp, argb, yuv)
                            inBuf.put(yuv)
                            codec.queueInputBuffer(inIdx, 0, yuv.size, frame.ptsUs, 0)
                        }
                    }
                }
                drainEncoder(codec, muxer, bufferInfo, false, trackIndex, muxerStarted).also {
                    trackIndex = it.first
                    muxerStarted = it.second
                }
            }

            val eosIdx = codec.dequeueInputBuffer(10_000)
            if (eosIdx >= 0) {
                val eosPts = (System.nanoTime() - startNs) / 1000L
                codec.queueInputBuffer(eosIdx, 0, 0, eosPts, MediaCodec.BUFFER_FLAG_END_OF_STREAM)
            }
            drainEncoder(codec, muxer, bufferInfo, true, trackIndex, muxerStarted).also {
                trackIndex = it.first
                muxerStarted = it.second
            }

            if (muxerStarted) {
                muxer.stop()
            }
            muxer.release()
            muxer = null
            codec.stop()
            codec.release()
            codec = null

            val savedName = publishToMovies(tempFile)
            tempFile.delete()
            onFinished("Saved video: Movies/CamLink/$savedName")
        } catch (e: Exception) {
            tempFile.delete()
            onFinished("Video save failed: ${e.message}")
        } finally {
            try { codec?.release() } catch (_: Exception) { }
            try { muxer?.release() } catch (_: Exception) { }
        }
    }

    private fun drainEncoder(
        codec: MediaCodec,
        muxer: MediaMuxer,
        bufferInfo: MediaCodec.BufferInfo,
        endOfStream: Boolean,
        curTrack: Int,
        curStarted: Boolean
    ): Pair<Int, Boolean> {
        var track = curTrack
        var started = curStarted
        while (true) {
            val outIdx = codec.dequeueOutputBuffer(bufferInfo, if (endOfStream) 10_000 else 0)
            if (outIdx == MediaCodec.INFO_TRY_AGAIN_LATER) {
                if (!endOfStream) break
            } else if (outIdx == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                track = muxer.addTrack(codec.outputFormat)
                muxer.start()
                started = true
            } else if (outIdx >= 0) {
                val encoded = codec.getOutputBuffer(outIdx)
                if (encoded != null && bufferInfo.size > 0 && started &&
                    (bufferInfo.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0
                ) {
                    encoded.position(bufferInfo.offset)
                    encoded.limit(bufferInfo.offset + bufferInfo.size)
                    muxer.writeSampleData(track, encoded, bufferInfo)
                }
                codec.releaseOutputBuffer(outIdx, false)
                if ((bufferInfo.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) break
            }
        }
        return Pair(track, started)
    }

    private fun bitmapToNv12(bmp: Bitmap, argb: IntArray, yuv: ByteArray) {
        bmp.getPixels(argb, 0, width, 0, 0, width, height)
        var yIndex = 0
        var uvIndex = width * height
        var idx = 0
        for (j in 0 until height) {
            for (i in 0 until width) {
                val px = argb[idx++]
                val r = (px shr 16) and 0xFF
                val g = (px shr 8) and 0xFF
                val b = px and 0xFF

                val y = ((66 * r + 129 * g + 25 * b + 128) shr 8) + 16
                yuv[yIndex++] = y.coerceIn(0, 255).toByte()

                if (j % 2 == 0 && i % 2 == 0 && uvIndex + 1 < yuv.size) {
                    val u = ((-38 * r - 74 * g + 112 * b + 128) shr 8) + 128
                    val v = ((112 * r - 94 * g - 18 * b + 128) shr 8) + 128
                    yuv[uvIndex++] = u.coerceIn(0, 255).toByte()
                    yuv[uvIndex++] = v.coerceIn(0, 255).toByte()
                }
            }
        }
    }

    private fun publishToMovies(tempFile: File): String {
        val ts = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
        val name = "VID_$ts.mp4"
        val resolver = context.contentResolver
        val cv = ContentValues().apply {
            put(MediaStore.Video.Media.DISPLAY_NAME, name)
            put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                put(MediaStore.Video.Media.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/CamLink")
                put(MediaStore.Video.Media.IS_PENDING, 1)
            }
        }
        val uri = resolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, cv)
            ?: throw IllegalStateException("MediaStore video insert failed")
        resolver.openOutputStream(uri)?.use { out ->
            tempFile.inputStream().use { input -> input.copyTo(out) }
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            cv.clear()
            cv.put(MediaStore.Video.Media.IS_PENDING, 0)
            resolver.update(uri, cv, null, null)
        }
        return name
    }
}