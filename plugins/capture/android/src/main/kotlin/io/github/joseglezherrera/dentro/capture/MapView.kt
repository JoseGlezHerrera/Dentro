package io.github.joseglezherrera.dentro.capture

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.util.AttributeSet
import android.view.View
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

/**
 * The place from above: what is recorded is lit, what was only seen from one point is half lit, and what is still missing is
 * only an outline. What is ahead of the person is at the top.
 */
class MapView(context: Context, attributes: AttributeSet?) : View(context, attributes) {
    private val density = resources.displayMetrics.density
    private val lit = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = context.getColor(R.color.capture_lamp) }
    private val dim = Paint(lit).apply { alpha = 110 }
    private val outline = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        color = context.getColor(R.color.capture_paper)
        strokeWidth = 1.5f * density
    }
    private val person = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = context.getColor(R.color.capture_paper) }
    private val edge = Paint(person).apply { color = context.getColor(R.color.capture_night) }
    private val arrow = Path().apply {
        moveTo(0f, -11 * density)
        lineTo(8 * density, 9 * density)
        lineTo(0f, 4 * density)
        lineTo(-8 * density, 9 * density)
        close()
    }
    private var plan = emptyMap<Pair<Int, Int>, Known>()
    private var here = Spot(0f, 0f, 0f)
    private var yaw = 0f
    private var reach = NEAR

    fun show(plan: Map<Pair<Int, Int>, Known>, here: Spot) {
        this.plan = plan
        this.here = here
        val far = plan.keys.maxOfOrNull { (x, z) -> hypot(middle(x) - here.x, middle(z) - here.z) } ?: 0f
        reach += (min(max(far + Covered.CELL, NEAR), FAR) - reach) * 0.2f // it does not jump
        invalidate()
    }

    fun turn(yaw: Float) {
        this.yaw = yaw
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val scale = min(width, height) / 2f / reach
        val half = Covered.CELL * scale / 2 - density / 2
        canvas.translate(width / 2f, height / 2f)
        canvas.save()
        canvas.rotate(-yaw)
        for ((at, known) in plan) {
            val (x, z) = (middle(at.first) - here.x) * scale to (middle(at.second) - here.z) * scale
            if (hypot(x, z) + half > width / 2f) continue
            val paint = when (known) {
                Known.DONE -> lit
                Known.ONCE -> dim
                Known.FAR -> outline
            }
            canvas.drawRect(x - half, z - half, x + half, z + half, paint)
        }
        canvas.restore()
        canvas.save()
        canvas.scale(1.35f, 1.35f)
        canvas.drawPath(arrow, edge)
        canvas.restore()
        canvas.drawPath(arrow, person)
    }

    private fun middle(square: Int): Float = (square + 0.5f) * Covered.CELL

    private companion object {
        const val NEAR = 2.5f
        const val FAR = 9f
    }
}
