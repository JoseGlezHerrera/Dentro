package io.github.joseglezherrera.dentro.capture

/**
 * Keeps the exposure still, so that the same wall has the same colour in every frame. It only lets it move when the
 * picture would be lost, such as when walking from a sunny room into a corridor.
 */
class Exposure {
    /** What the camera should be doing now. */
    var locked = false
        private set
    private var since: Long? = null

    /** [settled] is whether the camera is happy with the light it has, and there is enough. Tells whether [locked] has changed. */
    fun sees(at: Long, brightness: Float, settled: Boolean): Boolean {
        val change = if (locked) brightness !in 30f..200f else settled && brightness in 38f..195f
        if (!change) {
            since = null
            return false
        }
        if (at - (since ?: at.also { since = it }) < 700) return false
        since = null
        locked = !locked
        return true
    }
}
