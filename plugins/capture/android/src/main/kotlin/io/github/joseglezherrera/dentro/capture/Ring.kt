package io.github.joseglezherrera.dentro.capture

import kotlin.math.abs

/** The directions already seen, as a ring around the person. */
class Ring(val cells: Int = 24) {
    private val seen = BooleanArray(cells)
    private val size = 360f / cells

    operator fun get(cell: Int): Boolean = seen[cell]

    val share: Float get() = seen.count { it }.toFloat() / cells

    /** Marks what the camera sees when it looks towards [yaw]. Tells whether any of it was new. */
    fun see(yaw: Float): Boolean {
        var news = false
        for (cell in 0 until cells) {
            if (!seen[cell] && abs(turn(yaw, middle(cell))) <= REACH) {
                seen[cell] = true
                news = true
            }
        }
        return news
    }

    /** How far to turn from [yaw] to reach the nearest direction still to be seen, negative to the left. */
    fun gap(yaw: Float): Float? =
        (0 until cells).filterNot { seen[it] }.map { turn(yaw, middle(it)) }.minByOrNull { abs(it) }

    private fun middle(cell: Int): Float = (cell + 0.5f) * size

    private companion object {
        /** Upright, a phone sees about 43 degrees across. The edges do not count: they need company from the next frame. */
        const val REACH = 16f
    }
}
