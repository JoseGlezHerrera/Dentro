package io.github.joseglezherrera.dentro.capture

import kotlin.math.abs
import kotlin.math.ln
import kotlin.math.min

/** What the person has to know now. One thing at a time, and the ones that come first matter more. */
enum class Say {
    DARK, SLOWER, UPRIGHT, BARE, RAISE, LOWER, // something to put right
    LEFT, RIGHT, CLOSER, ASIDE, // a side still to be seen, or a part where they have not been
    AHEAD, DOWN, UP, DONE, // the lap they are on
}

/** What spoiled a good part of the recording. */
enum class Doubt { FAST, DARK, BARE }

/**
 * Watches a recording as it happens and decides what to say. It knows nothing about cameras or screens: it is told how
 * the phone moves and what the frames look like. Times are in milliseconds.
 */
class Guide(private val start: Long) {
    /** What has been seen looking ahead, down and up. */
    val rings = List(3) { Ring() }
    /** Which of them the person is being asked for. 3 when there is nothing left to ask. */
    var lap = 0
        private set
    var says = Say.AHEAD
        private set

    private val dark = Steady(1000)
    private val fast = Steady(300)
    private val tilted = Steady(1000)
    private val bare = Steady(1200)
    private val low = Steady(2500)
    private val high = Steady(2500)

    private var left: Left? = null
    private var done = 0
    private var speed = 0f
    private var light = Light(null, null)
    private var news = start
    private var insisted = 0L
    private var moved = start
    private var looked = start
    private var wasFast = 0L
    private var wasDark = 0L
    private var wasBare = 0L

    /** The phone looks towards [aim] and turns at [speed] degrees per second. */
    fun moves(at: Long, aim: Aim, speed: Float) {
        val passed = at - moved
        moved = at
        this.speed += (speed - this.speed) * min(1f, passed / SMOOTH)
        val hurried = this.speed > limit(light)
        if (hurried) wasFast += passed
        val upright = abs(aim.pitch) > 60 || abs(aim.roll) < 35
        fast.update(at, hurried)
        tilted.update(at, !upright)
        low.update(at, lap < 3 && aim.pitch < TILTS[lap].start)
        high.update(at, lap < 3 && aim.pitch > TILTS[lap].endInclusive)

        val band = if (aim.pitch < TILTS[1].endInclusive) 1 else if (aim.pitch > TILTS[2].start) 2 else 0
        val counts = !hurried && upright && !dark.on
        val new = counts && rings[band].see(aim.yaw)
        // What cannot count for this lap does not use up the patience: nobody has gone round looking up if they never looked up.
        // But not for ever: whoever does not want to, or cannot, has understood by now.
        val astray = lap < 3 && band != lap
        if (counts && astray) insisted += passed
        if (!counts || (astray && insisted < STUBBORN)) news += passed else if (new) news = at
        if (lap < 3 && (rings[lap].share >= COMPLETE || at - news > PATIENCE)) {
            do lap++ while (lap < 3 && rings[lap].share >= COMPLETE)
            news = at
            insisted = 0
        }
        says = choose(at, aim)
    }

    /** With a camera that knows where it is: the nearest part still to be recorded, if there is any, and how much is [done]. */
    fun stands(at: Long, left: Left?, done: Int) {
        this.left = left
        if (lap == 3 && done >= this.done + NEW) news = at
        if (lap < 3 || done >= this.done + NEW) this.done = done
    }

    /** Behind a window nobody can walk: after a while in which nothing new comes in, it does not insist. */
    private fun lacking(at: Long): Left? = left.takeIf { at - news <= PATIENCE }

    /** A frame has been looked at. [light] is what the camera did to take it. */
    fun sees(at: Long, look: Look, light: Light) {
        val passed = at - looked
        looked = at
        this.light = light
        val gloomy = gloomy(look.brightness, light.iso)
        val empty = look.detail < 0.2f && !fast.on && !gloomy
        if (gloomy) wasDark += passed
        if (empty) wasBare += passed
        dark.update(at, gloomy)
        bare.update(at, empty)
    }

    private fun choose(at: Long, aim: Aim): Say {
        val left = lacking(at)
        if (lap == 3 && left == null) return Say.DONE
        if (dark.on) return Say.DARK
        if (fast.on) return Say.SLOWER
        if (tilted.on) return Say.UPRIGHT
        // Looking down or up, what fills the picture is the floor or the ceiling, and moving away does not help.
        if (bare.on) {
            if (lap == 0 || lap == 3) return Say.BARE
            if (aim.pitch < -35) return Say.RAISE
            if (aim.pitch > 25) return Say.LOWER
        }
        if (low.on) return Say.RAISE
        if (high.on) return Say.LOWER
        if (lap == 3) return left!!.says()
        // Most of the lap is there and nothing new has come up for a while: point at what is missing.
        if (rings[lap].share >= MOST && at - news > 6000) {
            rings[lap].gap(aim.yaw)?.let { return if (it < 0) Say.LEFT else Say.RIGHT }
        }
        return listOf(Say.AHEAD, Say.DOWN, Say.UP)[lap]
    }

    /** Whether stopping now would leave out a good part of the place. */
    fun tooSoon(at: Long): Boolean = at - start < 40_000 || (lap == 0 && rings[0].share < MOST) || lacking(at) != null

    /** What to warn about once it is over, if there was too much of it. */
    fun doubt(at: Long): Doubt? {
        val whole = (at - start).toFloat()
        return when {
            wasDark / whole > 0.4f -> Doubt.DARK
            wasFast / whole > 0.25f -> Doubt.FAST
            wasBare / whole > 0.3f -> Doubt.BARE
            else -> null
        }
    }

    private companion object {
        const val SMOOTH = 250f
        const val COMPLETE = 0.9f
        const val MOST = 0.6f
        /** Not every place goes all the way round: after this long without anything new, the lap is over. */
        const val PATIENCE = 25_000
        /** How many more cubes of the place have to be done to say that something new is coming in. */
        const val NEW = 12
        const val STUBBORN = 15_000
        /**
         * How far down and up the phone can point in each lap. Somebody who was not told spent the three of them at 20 degrees
         * down. Asked to point "a little up", people do it by 9 to 14 degrees, and that is enough: a phone sees 35 further up.
         */
        val TILTS = listOf(-28f..28f, -90f..-20f, 7f..90f)
    }
}

/** What is missing, from where the phone is: how far to [turn], negative to the left, how much [higher] to point, and how far [away] it is. */
data class Left(val turn: Float, val higher: Float, val away: Float, val once: Boolean = false) {
    internal fun says(): Say = when {
        turn < -25 -> Say.LEFT
        turn > 25 -> Say.RIGHT
        higher > 30 -> Say.RAISE
        higher < -30 -> Say.LOWER
        away > 2 && !once -> Say.CLOSER
        else -> Say.ASIDE // near enough, but only seen from one place
    }
}

/**
 * Whether there is too little light. How much the camera amplifies it says it best: with the exposure still, the dark
 * corners of a room with its lamps on are already at 40.
 */
internal fun gloomy(brightness: Float, iso: Int?): Boolean = if (iso == null) brightness < 45 else brightness < 30 || iso >= 1600

/**
 * How fast the phone can turn, in degrees per second, before the frames blur: what matters is how much it turns while the
 * camera takes each one. A Galaxy A35 takes 30 ms indoors, and also in the shade with light to spare. If a phone does
 * not tell, it is guessed from how much it amplifies the light. In recordings made with that one, outdoors they stay
 * sharp at 60 degrees per second, and with 30 ms they have lost 14 % of their detail at 12, and 26 % at 20.
 */
internal fun limit(light: Light): Float {
    if (light.millis != null) return (BLUR * 1000 / light.millis).coerceIn(20f, 60f)
    val iso = light.iso
    if (iso == null || iso >= 400) return 30f
    if (iso <= 100) return 60f
    return 60f - 30f * (ln(iso / 100f) / ln(4f))
}

/** How much it can turn during one picture, in degrees. */
private const val BLUR = 0.6f

/** A yes that does not flicker: it needs [after] milliseconds to appear, and stays long enough to be read. */
internal class Steady(private val after: Long, private val stays: Long = 1500) {
    private var since: Long? = null
    private var until = 0L
    var on = false
        private set

    fun update(at: Long, now: Boolean) {
        if (now) {
            if (at - (since ?: at.also { since = it }) >= after) {
                on = true
                until = at + stays
            }
        } else {
            since = null
            if (at >= until) on = false
        }
    }
}
