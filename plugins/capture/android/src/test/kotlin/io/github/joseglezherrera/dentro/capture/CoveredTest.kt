package io.github.joseglezherrera.dentro.capture

import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** A yard of 6 x 5 m and a shed of 3 x 3 m behind a door one metre wide, as seen by somebody walking in them. */
private class Yard {
    val covered = Covered()
    private val walls = listOf( // x and z at each end
        listOf(0f, 0f, 6f, 0f), listOf(0f, 0f, 0f, 5f), listOf(0f, 5f, 6f, 5f), listOf(6f, 0f, 6f, 2f), listOf(6f, 3f, 6f, 5f),
        listOf(6f, 1f, 9f, 1f), listOf(9f, 1f, 9f, 4f), listOf(6f, 4f, 9f, 4f),
    )

    /** Looks from ([x], [z]) towards [yaw], where 0 is towards -z and it grows clockwise, with a phone that sees 43 by 70 degrees. */
    fun look(x: Float, z: Float, yaw: Float, pitch: Float = -10f) {
        val seen = mutableListOf<Float>()
        for (across in -20..20 step 2) for (up in -34..34 step 3) {
            val (turn, tilt) = (yaw + across) * PI / 180 to (pitch + up) * PI / 180
            val (dx, dy, dz) = Triple((sin(turn) * cos(tilt)).toFloat(), sin(tilt).toFloat(), (-cos(turn) * cos(tilt)).toFloat())
            var far = Float.MAX_VALUE
            for ((a, b, c, d) in walls) {
                val on = if (a == c) (a - x) / dx else (b - z) / dz
                val at = if (a == c) z + on * dz else x + on * dx
                val range = if (a == c) minOf(b, d)..maxOf(b, d) else minOf(a, c)..maxOf(a, c)
                if (on > 0 && at in range) far = minOf(far, on)
            }
            if (dy < 0) far = minOf(far, -EYES / dy)
            if (far < 12 && EYES + far * dy < 3) seen += listOf(x + far * dx, EYES + far * dy, z + far * dz)
        }
        covered.look(Spot(x, EYES, z), seen.toFloatArray())
    }

    /** Goes round a circle looking at what is outside of it, as the app asks. */
    fun round(x: Float, z: Float, radius: Float) {
        for (at in 0 until 360 step 5) for (pitch in listOf(-30f, 0f, 25f)) {
            look(x + radius * sin(at * PI.toFloat() / 180), z - radius * cos(at * PI.toFloat() / 180), at.toFloat(), pitch)
        }
    }

    private companion object { const val EYES = 1.5f }
}

class CoveredTest {
    @Test
    fun `it knows that nobody has been in the shed`() {
        val yard = Yard()
        yard.round(3f, 2.5f, 1.3f)
        val missing = yard.covered.missing(Spot(3f, 1.5f, 2.5f))
        assertEquals("$missing", 1, missing.size)
        assertTrue("$missing", missing[0].middle.x > 5.9f)
        val (turn, _) = towards(Spot(3f, 1.5f, 2.5f), Aim(0f, 0f, 0f), missing[0].middle)
        assertEquals(90f, turn, 25f) // it is to the right of somebody who looks ahead

        yard.round(7.5f, 2.5f, 0.6f)
        assertEquals(emptyList<Missing>(), yard.covered.missing(Spot(7.5f, 1.5f, 2.5f)))
        assertTrue(yard.covered.plan().values.count { it == Known.DONE } > 60)
    }

    @Test
    fun `turning on the spot finishes nothing`() {
        val yard = Yard()
        repeat(3) { yard.round(3f, 2.5f, 0f) }
        assertEquals(0, yard.covered.done)
        assertTrue(yard.covered.missing(Spot(3f, 1.5f, 2.5f)).sumOf { it.cells } > 20)
    }

    @Test
    fun `where they have already been, it only asks for a step to one side, and only while they are there`() {
        // A shelf 2 m wide, seen from a bit more than one metre away, but always from the same point.
        val covered = Covered()
        val shelf = FloatArray(3 * 20 * 8) { val n = it / 3; if (it % 3 == 0) n % 20 * 0.1f else if (it % 3 == 1) 0.5f + n / 20 * 0.2f else -1.2f }
        repeat(5) { covered.look(Spot(1f, 1.5f, 0f), shelf) }
        val beside = covered.missing(Spot(1f, 1.5f, 0f))
        assertEquals("$beside", listOf(true), beside.map { it.once })
        assertEquals(emptyList<Missing>(), covered.missing(Spot(1f, 1.5f, 4f)))
        assertTrue(Known.ONCE in covered.plan().values)
        repeat(5) { covered.look(Spot(1.5f, 1.5f, 0f), shelf) }
        assertEquals(emptyList<Missing>(), covered.missing(Spot(1f, 1.5f, 0f)))
    }

    @Test
    fun `what is far from every step is somebody else's place`() {
        val covered = Covered()
        repeat(5) { covered.look(Spot(0f, 1.5f, 0f), FloatArray(300) { if (it % 3 == 0) 20f + it / 60f else if (it % 3 == 1) it / 150f else 0f }) }
        assertEquals(emptyList<Missing>(), covered.missing(Spot(0f, 1.5f, 0f)))
    }

    @Test
    fun `it sends them to what is big, near and ahead, and does not change its mind`() {
        val (here, aim) = Spot(0f, 1.5f, 0f) to Aim(0f, 0f, 0f)
        val ahead = Missing(Spot(0f, 1f, -2f), 6, 2f)
        val behind = Missing(Spot(0f, 1f, 1.5f), 6, 1.5f)
        val big = Missing(Spot(3f, 1f, -3f), 30, 4.2f)
        assertEquals(ahead, next(listOf(behind, ahead), here, aim, null))
        assertEquals(behind, next(listOf(behind, ahead), here, aim, Spot(0.3f, 1f, 1.5f)))
        assertEquals(big, next(listOf(big, Missing(Spot(0f, 1f, -3.5f), 4, 3.5f)), here, aim, null))
        assertEquals(null, next(emptyList(), here, aim, null))
    }

    @Test
    fun `it says which way to turn, and how far up`() {
        val (left, up) = towards(Spot(0f, 1.5f, 0f), Aim(45f, 0f, 0f), Spot(0f, 3.5f, -2f))
        assertEquals(-45f, left, 0.1f)
        assertEquals(45f, up, 0.1f)
    }

    @Test
    fun `it knows where what the camera sees is`() {
        // A wall 2 metres ahead of a phone at (1, 1.5, 3) that looks east: the camera's x goes south, and its back is west.
        val (width, height) = 12 to 9
        val depth = ByteBuffer.allocate(width * height * 2).order(ByteOrder.LITTLE_ENDIAN)
        val trust = ByteBuffer.allocate(width * height)
        for (at in 0 until width * height) {
            depth.putShort(at * 2, if (at == 0) 9000 else 2000)
            trust.put(at, if (at == 3) 10 else 127.toByte().plus(100).toByte())
        }
        val pose = floatArrayOf(0f, 0f, 1f, 0f, 0f, 1f, 0f, 0f, -1f, 0f, 0f, 0f, 1f, 1.5f, 3f, 1f)
        val points = Shot(depth, width * 2, trust, width, width, height).spread(1f, 1f, 0.5f, 0.5f, pose)
        assertEquals(3 * (4 * 3 - 2), points.size) // one is too far, and another one is not to be trusted
        for (i in points.indices step 3) assertEquals(3f, points[i], 0.001f)
        // The first one left is the third from the left in the top row: to the south, and above the phone.
        assertEquals(1.5f + 2 * (0.5f - 0.5f / 9), points[1], 0.001f)
        assertEquals(3f + 2 * (6.5f / 12 - 0.5f), points[2], 0.001f)
        assertEquals(90f, aimOf(1f, 0f, 0f).yaw, 0.01f)
        assertEquals(0f, aimOf(0f, 0f, -1f).yaw, 0.01f)
        assertEquals(30f, aimOf(0f, 0.5f, -0.866f).pitch, 0.1f)
    }
}
