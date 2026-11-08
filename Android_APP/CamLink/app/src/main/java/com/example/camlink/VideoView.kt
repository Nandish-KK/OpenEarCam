package com.example.camlink

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.view.View
import kotlin.math.min

/** Draws the camera frame, optionally rotated (gyro) and optionally clipped to a circle. */
class VideoView(context: Context) : View(context) {

    @Volatile private var bmp: Bitmap? = null
    @Volatile private var angle = 0f

    var circle = false
        set(v) { field = v; postInvalidate() }
    var rotateEnabled = true
        set(v) { field = v; postInvalidate() }
    var invertRotation = false
        set(v) { field = v; postInvalidate() }
    var hint: String? = null
        set(v) { field = v; postInvalidate() }

    private val paint = Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG)
    private val ring = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 3f
        color = 0x66FFFFFF
    }
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        textAlign = Paint.Align.CENTER
        textSize = 16f * resources.displayMetrics.density
    }
    private val clip = Path()

    /** Safe to call from any thread. */
    fun setFrame(b: Bitmap, rollDeg: Float) {
        bmp = b
        angle = rollDeg
        postInvalidate()
    }

    override fun onDraw(c: Canvas) {
        val w = width.toFloat()
        val h = height.toFloat()
        val cx = w / 2f
        val cy = h / 2f

        // Always repaint the whole view, every frame. Without this, any pixel this draw
        // doesn't explicitly touch (letterbox bars, a corner the rotated image no longer
        // reaches, anything outside this frame's clip) keeps showing whatever was drawn
        // there last time - across a rotating image that looks like overlapping, mirrored
        // copies of the feed, worse the more the roll angle changes between frames.
        c.drawColor(Color.BLACK)

        val b = bmp
        if (b != null) {
            val bw = b.width.toFloat()
            val bh = b.height.toFloat()
            c.save()
            val s: Float
            if (circle) {
                // Circle diameter = frame height, so the circle always lies inside the image
                // and stays fully covered while the image rotates underneath it. This clip
                // is intentionally a fixed screen-space "porthole" - it must NOT rotate with
                // the image - so it stays here, before translate/rotate.
                val d = min(w, h)
                s = d / min(bw, bh)
                clip.reset()
                clip.addCircle(cx, cy, d / 2f, Path.Direction.CW)
                c.clipPath(clip)
                c.translate(cx, cy)
                if (rotateEnabled) c.rotate(if (invertRotation) angle else -angle)
            } else {
                // Unlike the circle case, this clip bounds the image's own rectangular
                // edge and must rotate together with the image, not stay screen-aligned -
                // so translate/rotate happen FIRST, and the clip is expressed in that
                // local (post-rotation) space, centered on the origin.
                s = min(w / bw, h / bh)
                c.translate(cx, cy)
                if (rotateEnabled) c.rotate(if (invertRotation) angle else -angle)
                c.clipRect(-bw * s / 2f, -bh * s / 2f, bw * s / 2f, bh * s / 2f)
            }
            c.scale(s, s)
            c.drawBitmap(b, -bw / 2f, -bh / 2f, paint)
            c.restore()
            if (circle) c.drawCircle(cx, cy, min(w, h) / 2f - 1.5f, ring)
        }
        val hnt = hint
        if (hnt != null) c.drawText(hnt, cx, cy, text)
    }
}