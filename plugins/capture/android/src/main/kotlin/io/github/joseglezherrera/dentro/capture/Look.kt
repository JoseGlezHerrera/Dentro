package io.github.joseglezherrera.dentro.capture

import java.nio.ByteBuffer
import kotlin.math.abs
import kotlin.math.max

/**
 * A frame in two numbers. [brightness] goes from 0, black, to 255. [detail] is the share of the picture with something
 * to recognise in it, from 0 to 1: a plain wall has almost none, and neither has a blurred frame.
 */
data class Look(val brightness: Float, val detail: Float)

/** How much the camera amplifies what it gets, and how many [millis] it takes for each picture, if it tells. */
data class Light(val iso: Int?, val millis: Float?)

private const val CELL = 40
private const val STEP = 2
/** Two pixels this different are an edge, and not the noise of the sensor. */
private const val EDGE = 18
/** A cell with fewer edges than this has nothing to recognise. */
private const val ENOUGH = 8

/**
 * Looks at the brightness plane of a frame of about 640 x 360. In 540 frames of real recordings it follows how many
 * points the solver recognised: below 0.2 of detail it could place 4 of 20, and above 0.3, more than 8 of every 10.
 */
fun look(luma: ByteBuffer, stride: Int, width: Int, height: Int): Look {
    fun at(x: Int, y: Int): Int = luma.get(y * stride + x).toInt() and 0xff
    var sum = 0L
    var pixels = 0
    var cells = 0
    var detailed = 0
    for (top in 0..height - CELL step CELL) for (left in 0..width - CELL step CELL) {
        var edges = 0
        for (y in top until top + CELL - STEP step STEP) for (x in left until left + CELL - STEP step STEP) {
            val here = at(x, y)
            sum += here
            pixels++
            if (max(abs(at(x + STEP, y) - here), abs(at(x, y + STEP) - here)) > EDGE) edges++
        }
        cells++
        if (edges >= ENOUGH) detailed++
    }
    return Look(sum.toFloat() / pixels, detailed.toFloat() / cells)
}
