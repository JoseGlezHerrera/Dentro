package io.github.joseglezherrera.dentro.capture

import kotlin.math.asin
import kotlin.math.atan2

/**
 * Where the back camera looks, in degrees. [yaw] grows clockwise, [pitch] is positive towards the ceiling, and [roll] is
 * 0 with the phone upright.
 */
data class Aim(val yaw: Float, val pitch: Float, val roll: Float)

/** From the phone's rotation vector: how it is turned with respect to the ground. */
fun aim(rotation: FloatArray): Aim {
    val (x, y, z, w) = rotation
    val east = -2 * (x * z + w * y)
    val north = -2 * (y * z - w * x)
    val up = -(1 - 2 * (x * x + y * y))
    return Aim(
        yaw = degrees(atan2(east, north)),
        pitch = degrees(asin(up.coerceIn(-1f, 1f))),
        roll = degrees(atan2(2 * (x * z - w * y), 2 * (y * z + w * x))),
    )
}

/** The same, from the direction itself, in a world where x goes east, y up and z south. The roll is not in it. */
internal fun aimOf(east: Float, up: Float, south: Float): Aim = Aim(degrees(atan2(east, -south)), degrees(asin(up.coerceIn(-1f, 1f))), 0f)

internal fun degrees(radians: Float): Float = Math.toDegrees(radians.toDouble()).toFloat()

/** The short way from one direction to another, from -180 to 180. */
internal fun turn(from: Float, to: Float): Float = ((to - from) % 360 + 540) % 360 - 180
