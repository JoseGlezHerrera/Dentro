package io.github.joseglezherrera.dentro.capture

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import android.util.AttributeSet
import android.view.View

/** The ring around the button: it fills with light as the person looks around. What is ahead of them is at the top. */
class RingView(context: Context, attributes: AttributeSet?) : View(context, attributes) {
    private val density = resources.displayMetrics.density
    private val seen = pencil(context.getColor(R.color.capture_lamp), 10f)
    private val unseen = pencil(context.getColor(R.color.capture_unseen), 10f)
    private val marker = pencil(context.getColor(R.color.capture_paper), 4f)
    private val bounds = RectF()
    private var ring: Ring? = null
    private var yaw = 0f

    private fun pencil(colour: Int, width: Float) = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        color = colour
        strokeWidth = width * density
    }

    fun show(ring: Ring?, yaw: Float) {
        this.ring = ring
        this.yaw = yaw
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val ring = ring ?: return
        val inset = 12 * density
        bounds.set(inset, inset, width - inset, height - inset)
        val size = 360f / ring.cells
        for (cell in 0 until ring.cells) {
            canvas.drawArc(bounds, cell * size - yaw - 90 + 1.5f, size - 3, false, if (ring[cell]) seen else unseen)
        }
        canvas.drawLine(width / 2f, 2 * density, width / 2f, 22 * density, marker)
    }
}
