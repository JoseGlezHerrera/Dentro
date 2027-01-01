package io.github.joseglezherrera.dentro.capture

import java.nio.ByteBuffer

/** How far each point of a picture is, in millimetres, and how much to [trust] it, from 0 to 255. 0 millimetres is not known. */
internal class Shot(
    private val depth: ByteBuffer, private val depthStride: Int,
    private val trust: ByteBuffer, private val trustStride: Int,
    private val width: Int, private val height: Int,
) {
    /**
     * Where those points are. The lens is told in shares of the picture: [fx] and [fy] are its focal length, and [cx] and
     * [cy] its middle. [pose] turns what the camera sees, with x to the right, y up and z backwards, into the place.
     */
    fun spread(fx: Float, fy: Float, cx: Float, cy: Float, pose: FloatArray): FloatArray {
        val points = FloatArray((width / STEP + 1) * (height / STEP + 1) * 3)
        var count = 0
        for (row in 0 until height step STEP) for (column in 0 until width step STEP) {
            val far = (depth.getShort(row * depthStride + column * 2).toInt() and 0xffff) / 1000f
            if (far !in NEAR..FAR || (trust.get(row * trustStride + column).toInt() and 0xff) < SURE) continue
            val x = far * ((column + 0.5f) / width - cx) / fx
            val y = -far * ((row + 0.5f) / height - cy) / fy
            for (axis in 0..2) points[count++] = pose[axis] * x + pose[4 + axis] * y - pose[8 + axis] * far + pose[12 + axis]
        }
        return points.copyOf(count)
    }

    private companion object {
        const val STEP = 3
        const val NEAR = 0.2f
        const val FAR = 8f
        const val SURE = 128
    }
}
