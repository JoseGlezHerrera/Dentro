package io.github.joseglezherrera.dentro.capture

import java.nio.ByteBuffer
import kotlin.math.cos
import kotlin.math.sin
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

private val ROOM = Look(brightness = 115f, detail = 0.5f)

/** Somebody recording a place, at 50 movements and 10 frames per second. */
private class Walk {
    val guide = Guide(0)
    var at = 0L
    var yaw = 0f
    var pitch = 0f
    var roll = 0f
    var look = ROOM
    var iso: Int? = 400
    var millis: Float? = null
    /** What they were told, without repetitions. */
    val told = mutableListOf(guide.says)

    fun go(seconds: Double, turning: Float = 0f): Walk {
        repeat((seconds * 50).toInt()) {
            at += 20
            yaw += turning / 50
            if (at % 100 == 0L) guide.sees(at, look, Light(iso, millis))
            guide.moves(at, Aim(yaw, pitch, roll), turning)
            if (guide.says != told.last()) told += guide.says
        }
        return this
    }
}

class GuideTest {
    @Test
    fun `three slow laps are all it asks for`() {
        val walk = Walk().go(34.0, turning = 9f)
        assertEquals(1, walk.guide.lap)
        walk.pitch = -30f
        walk.go(34.0, turning = 9f)
        walk.pitch = 30f
        walk.go(34.0, turning = 9f)
        assertEquals(listOf(Say.AHEAD, Say.DOWN, Say.UP, Say.DONE), walk.told)
        assertFalse(walk.guide.tooSoon(walk.at))
        assertNull(walk.guide.doubt(walk.at))
    }

    /** Somebody who has gone round three times. */
    private fun round(up: Float = 30f) = Walk().apply {
        for (tilt in listOf(0f, -30f, up)) {
            pitch = tilt
            go(34.0, turning = 9f)
        }
        pitch = 0f
    }

    @Test
    fun `it does not say that it is over while it knows of a part where they have not been`() {
        val walk = round()
        fun told(left: Left?, done: Int): Say {
            walk.guide.stands(walk.at, left, done)
            return walk.go(0.1).guide.says
        }
        assertEquals(Say.DONE, told(null, 500))
        assertEquals(Say.RIGHT, told(Left(90f, 0f, 4f), 600))
        assertTrue(walk.guide.tooSoon(walk.at))
        assertEquals(Say.LEFT, told(Left(-40f, 0f, 4f), 600))
        assertEquals(Say.CLOSER, told(Left(10f, 0f, 4f), 600))
        assertEquals(Say.ASIDE, told(Left(10f, 0f, 1f), 620))
        assertEquals(Say.ASIDE, told(Left(10f, 0f, 2.4f, once = true), 620)) // they have been closer than that already
        assertEquals(Say.RAISE, told(Left(0f, 50f, 1f), 620))
        walk.iso = 3000
        assertEquals(Say.DARK, walk.go(2.0).guide.says) // what spoils the recording still comes first
        walk.iso = 400
        walk.go(3.0)
        assertEquals(Say.DONE, told(null, 640))
        assertFalse(walk.guide.tooSoon(walk.at))
    }

    @Test
    fun `it does not insist on a place where nobody can go`() {
        val walk = round()
        val window = Left(0f, 0f, 3f)
        walk.guide.stands(walk.at, window, 500)
        assertEquals(Say.CLOSER, walk.go(20.0).guide.says)
        walk.guide.stands(walk.at, window, 505) // hardly anything new
        assertEquals(Say.DONE, walk.go(8.0).guide.says)
        walk.guide.stands(walk.at, window, 540) // and now there is
        assertEquals(Say.CLOSER, walk.go(1.0).guide.says)
    }

    @Test
    fun `hurrying is noticed at once, and does not count as seen`() {
        val walk = Walk().go(4.0, turning = 90f)
        assertEquals(Say.SLOWER, walk.guide.says)
        assertTrue(walk.guide.rings[0].share < 0.2f)
        walk.go(4.0, turning = 5f)
        assertEquals(Say.AHEAD, walk.guide.says)
        assertEquals(Doubt.FAST, walk.guide.doubt(walk.at))
    }

    @Test
    fun `in the sun the phone can turn faster than indoors`() {
        fun told(iso: Int?) = Walk().apply { this.iso = iso }.go(5.0, turning = 45f).guide.says
        assertEquals(Say.AHEAD, told(iso = 50))
        assertEquals(Say.SLOWER, told(iso = 800))
        assertEquals(Say.SLOWER, told(iso = null))
        assertEquals(60f, limit(Light(100, null)), 0.01f)
        assertEquals(45f, limit(Light(200, null)), 0.01f)
        assertEquals(30f, limit(Light(400, null)), 0.01f)
    }

    @Test
    fun `how long the camera takes for each picture says it better than the light there is`() {
        // In the shade with light to spare, and the camera taking its time all the same.
        val walk = Walk().apply { iso = 50 }.apply { millis = 30f }.go(5.0, turning = 24f)
        assertEquals(Say.SLOWER, walk.guide.says)
        assertEquals(20f, limit(Light(50, 30f)), 0.01f)
        assertEquals(30f, limit(Light(50, 20f)), 0.01f)
        assertEquals(60f, limit(Light(800, 8f)), 0.01f)
    }

    @Test
    fun `it says what is wrong with what the camera sees`() {
        fun told(change: Walk.() -> Unit) = Walk().go(2.0, turning = 5f).apply(change).go(3.0, turning = 5f).guide.says
        assertEquals(Say.DARK, told { look = Look(20f, 0.4f) })
        assertEquals(Say.DARK, told { iso = 3200 })
        assertEquals(Say.BARE, told { look = Look(150f, 0.1f) })
        assertEquals(Say.UPRIGHT, told { roll = 90f })
        assertEquals(Say.RAISE, told { pitch = -42f })
        assertEquals(Say.LOWER, told { pitch = 40f })
        assertEquals(Say.AHEAD, told { })
    }

    @Test
    fun `a moment of anything is not worth mentioning`() {
        val walk = Walk().go(2.0, turning = 5f)
        walk.look = Look(150f, 0.05f)
        walk.go(0.8, turning = 5f)
        walk.look = ROOM
        walk.go(3.0, turning = 5f)
        assertEquals(listOf(Say.AHEAD), walk.told)
    }

    @Test
    fun `it points at the side that is missing`() {
        val walk = Walk().go(28.0, turning = 9f) // three quarters of the way round, to the right
        assertEquals(Say.AHEAD, walk.guide.says)
        walk.go(8.0)
        assertEquals(Say.RIGHT, walk.guide.says)
        walk.yaw = 20f // back at the beginning: now the nearest way is to the left
        walk.go(1.0)
        assertEquals(Say.LEFT, walk.guide.says)
        walk.go(16.0, turning = -9f)
        assertEquals(1, walk.guide.lap)
    }

    @Test
    fun `a place that does not go all the way round is not a dead end`() {
        val walk = Walk()
        for (pitch in listOf(0f, -30f, 30f)) {
            walk.pitch = pitch
            repeat(8) { walk.go(5.0, turning = if (it % 2 == 0) 15f else -15f) }
        }
        assertEquals(3, walk.guide.lap)
        assertEquals(Say.DONE, walk.guide.says)
    }

    @Test
    fun `it insists on pointing up, but not for ever`() {
        val walk = Walk().apply { pitch = -16f }.go(45.0, turning = 9f) // as in the first recording of a whole yard
        walk.go(4.0, turning = 9f)
        assertEquals(Say.LOWER, walk.guide.says)
        walk.go(15.0, turning = 9f)
        assertEquals(1, walk.guide.lap)
        walk.pitch = -30f
        walk.go(45.0, turning = 9f)
        assertEquals(2, walk.guide.lap)
        walk.go(4.0, turning = 9f)
        assertEquals(Say.RAISE, walk.guide.says)
        walk.go(15.0, turning = 9f)
        assertEquals(2, walk.guide.lap)
        walk.go(20.0, turning = 9f)
        assertEquals(Say.DONE, walk.guide.says)
    }

    @Test
    fun `a little up is enough`() {
        val walk = round(up = 10f) // what somebody did when they were asked for it
        assertEquals(Say.DONE, walk.guide.says)
        assertFalse(Say.RAISE in walk.told)
    }

    @Test
    fun `how much the camera amplifies the light says it better than the picture`() {
        assertFalse(gloomy(40f, iso = 600))
        assertTrue(gloomy(47f, iso = 2121))
        assertTrue(gloomy(20f, iso = 600))
        assertTrue(gloomy(40f, iso = null))
    }

    @Test
    fun `time in the dark does not finish anything`() {
        val walk = Walk()
        walk.look = Look(20f, 0.5f)
        walk.go(120.0, turning = 5f)
        assertEquals(0, walk.guide.lap)
        assertEquals(Say.DARK, walk.guide.says)
    }

    @Test
    fun `an empty ceiling is not a wall, and once everything is seen nothing else matters`() {
        val walk = Walk().go(40.0, turning = 9f)
        walk.pitch = -30f
        walk.go(40.0, turning = 9f)
        walk.pitch = 30f
        walk.look = Look(150f, 0.05f)
        walk.go(3.0, turning = 9f)
        assertEquals(Say.LOWER, walk.guide.says)
        walk.go(40.0, turning = 9f)
        assertEquals(Say.DONE, walk.guide.says)
        assertEquals(Say.DONE, walk.go(2.0, turning = 90f).guide.says)
    }

    @Test
    fun `stopping early is questioned`() {
        val walk = Walk().go(20.0, turning = 5f)
        assertTrue(walk.guide.tooSoon(walk.at))
        walk.go(30.0, turning = 9f)
        assertFalse(walk.guide.tooSoon(walk.at))
    }
}

class AimTest {
    /** The phone upright, turned to the right by [yaw], tilted towards the ceiling by [pitch] and leaning by [roll]. */
    private fun hold(yaw: Double, pitch: Double, roll: Double): Aim {
        fun about(x: Double, y: Double, z: Double, angle: Double): DoubleArray {
            val half = Math.toRadians(angle) / 2
            return doubleArrayOf(x * sin(half), y * sin(half), z * sin(half), cos(half))
        }
        operator fun DoubleArray.times(b: DoubleArray): DoubleArray {
            val (x, y, z, w) = this
            val (p, q, r, s) = b
            return doubleArrayOf(w * p + x * s + y * r - z * q, w * q - x * r + y * s + z * p, w * r + x * q - y * p + z * s, w * s - x * p - y * q - z * r)
        }
        val held = about(0.0, 0.0, 1.0, -yaw) * about(1.0, 0.0, 0.0, 90 + pitch) * about(0.0, 0.0, 1.0, roll)
        return aim(FloatArray(4) { held[it].toFloat() })
    }

    @Test
    fun `knows where the camera looks`() {
        for ((yaw, pitch) in listOf(0.0 to 0.0, 90.0 to 0.0, -135.0 to 20.0, 30.0 to -42.0)) {
            val aim = hold(yaw, pitch, 0.0)
            assertEquals(yaw.toFloat(), aim.yaw, 0.1f)
            assertEquals(pitch.toFloat(), aim.pitch, 0.1f)
            assertEquals(0f, aim.roll, 0.1f)
        }
        assertEquals(90f, kotlin.math.abs(hold(10.0, 0.0, 90.0).roll), 0.1f)
    }

    @Test
    fun `takes the short way round`() {
        assertEquals(20f, turn(350f, 10f), 0.001f)
        assertEquals(-20f, turn(10f, 350f), 0.001f)
        assertEquals(-30f, turn(-170f, 160f), 0.001f)
    }
}

class LookTest {
    private fun frame(pixel: (Int, Int) -> Int): Look {
        val (width, height, stride) = Triple(640, 360, 704) // the camera leaves room at the end of each row
        val luma = ByteBuffer.allocateDirect(stride * height)
        for (y in 0 until height) for (x in 0 until stride) luma.put(if (x < width) pixel(x, y).toByte() else 0)
        return look(luma, stride, width, height)
    }

    @Test
    fun `a wall has nothing to recognise, not even with noise or shadows`() {
        assertEquals(Look(200f, 0f), frame { _, _ -> 200 })
        assertEquals(0f, frame { x, y -> 120 + (x * 7 + y * 13) % 11 }.detail, 0f)
        assertEquals(0f, frame { x, _ -> 60 + x / 5 }.detail, 0f)
    }

    @Test
    fun `a shelf has it where the books are`() {
        val shelf = frame { x, y -> if (x < 320) 180 else if ((x / 6 + y / 40) % 2 == 0) 40 else 220 }
        assertEquals(0.5f, shelf.detail, 0.07f)
    }
}

class ExposureTest {
    @Test
    fun `it holds still until the picture would be lost`() {
        val exposure = Exposure()
        fun pass(from: Long, until: Long, brightness: Float, settled: Boolean) {
            for (at in from until until step 100) exposure.sees(at, brightness, settled)
        }
        pass(0, 2000, 120f, settled = false)
        assertFalse(exposure.locked)
        pass(2000, 3000, 120f, settled = true)
        assertTrue(exposure.locked)
        pass(3000, 6000, 40f, settled = true) // a dark corner of a room with its lamps on
        assertTrue(exposure.locked)
        pass(6000, 7000, 20f, settled = true)
        assertFalse(exposure.locked)
        pass(7000, 12_000, 20f, settled = true) // too dark for the camera to do any better
        assertFalse(exposure.locked)
        pass(12_000, 13_000, 110f, settled = true)
        assertTrue(exposure.locked)
    }
}
