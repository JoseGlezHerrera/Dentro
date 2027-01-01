package io.github.joseglezherrera.dentro.capture

import kotlin.math.abs
import kotlin.math.floor
import kotlin.math.hypot
import kotlin.math.min
import kotlin.math.sqrt

/** A point of the place, in metres. [y] goes up. */
data class Spot(val x: Float, val y: Float, val z: Float)

/** What a recording has of a square of the floor plan. [ONCE] is what they have been close to, but always from the same point. */
enum class Known { DONE, ONCE, FAR }

/**
 * A part of the place that has been seen, but not well enough. [middle] is the nearest of it, and [cells] how big it is, in
 * squares of [Covered.CELL]. With [once] they have already been there, and a step to one side is all it takes.
 */
data class Missing(val middle: Spot, val cells: Int, val away: Float, val once: Boolean = false)

/**
 * What a recording already has of a place. The place is cut in cubes, and one of them is done when it has been seen from
 * close enough and from two different places: that is what it takes to work out where it is. What was only seen from
 * across the yard is not done, and that is how it knows that nobody has been in the shed.
 */
class Covered {
    private class Cube(val x: Int, val y: Int, val z: Int) {
        var times = 0
        var from: Spot? = null
        var done = false
    }

    private val cubes = HashMap<Long, Cube>()
    private val walked = LinkedHashSet<Pair<Int, Int>>()
    /** How many cubes are done. While it grows, they are recording something new. */
    var done = 0
        private set

    /** The camera is at [here] and sees [points]: x, y and z of each one, one after another. */
    fun look(here: Spot, points: FloatArray, count: Int = points.size / 3) {
        walked += square(here.x) to square(here.z)
        for (i in 0 until count) {
            val (x, y, z) = Spot(points[3 * i], points[3 * i + 1], points[3 * i + 2])
            val (a, b, c) = Triple(floor(x / CUBE).toInt(), floor(y / CUBE).toInt(), floor(z / CUBE).toInt())
            val cube = cubes.getOrPut((a + HALF).toLong() shl 42 or ((b + HALF).toLong() shl 21) or (c + HALF).toLong()) { Cube(a, b, c) }
            cube.times++
            if (cube.done || distance(here, x, y, z) > CLOSE) continue
            val from = cube.from
            if (from == null) cube.from = here
            else if (apart(from, here, x, y, z) >= ANGLE && cube.times >= SURE) {
                cube.done = true
                done++
            }
        }
    }

    /** The floor plan: what there is of each square that has something in it. */
    fun plan(): Map<Pair<Int, Int>, Known> = known(squares())

    /**
     * The parts still to be recorded, from the nearest to [here] to the furthest. What is far from where they have walked is
     * not part of the place. And nobody is sent back to where they have already been, unless it is next to them or it is a lot.
     */
    fun missing(here: Spot): List<Missing> {
        val squares = squares()
        val known = known(squares).filterKeys { near(it, AROUND) }
        return (parts(here, squares, known.filterValues { it == Known.FAR }.keys, false) +
            parts(here, squares, known.filterValues { it == Known.ONCE }.keys, true).filter { it.away <= BESIDE || it.cells >= LOT })
            .sortedBy { it.away }
    }

    private fun parts(here: Spot, squares: Map<Pair<Int, Int>, List<Cube>>, which: Set<Pair<Int, Int>>, once: Boolean): List<Missing> {
        val left = which.toMutableSet()
        val found = mutableListOf<Missing>()
        while (left.isNotEmpty()) {
            val part = mutableListOf(left.first().also(left::remove))
            var next = 0
            while (next < part.size) {
                val (x, z) = part[next++]
                for (dx in -1..1) for (dz in -1..1) (x + dx to z + dz).let { if (left.remove(it)) part += it }
            }
            if (part.size < WORTH) continue
            val undone = part.flatMap { squares.getValue(it) }.filterNot { it.done }
            val nearest = part.minBy { (x, z) -> hypot(middle(x) - here.x, middle(z) - here.z) }
            val height = undone.map { (it.y + 0.5f) * CUBE }.average().toFloat()
            val spot = Spot(middle(nearest.first), height, middle(nearest.second))
            found += Missing(spot, part.size, hypot(spot.x - here.x, spot.z - here.z), once)
        }
        return found
    }

    private fun squares(): Map<Pair<Int, Int>, List<Cube>> =
        cubes.values.filter { it.times >= SURE }.groupBy { square((it.x + 0.5f) * CUBE) to square((it.z + 0.5f) * CUBE) }.filterValues { it.size >= 2 }

    /** The bare ground is done by walking next to it: people look at what is around them, and not at their feet. */
    private fun known(squares: Map<Pair<Int, Int>, List<Cube>>): Map<Pair<Int, Int>, Known> {
        val heights = squares.values.flatten().map { it.y }.sorted()
        val ground = (heights.getOrNull(heights.size / 20) ?: 0) + 1
        return squares.mapValues { (at, cubes) ->
            when {
                cubes.count { it.done } >= min(ENOUGH, (cubes.size + 1) / 2) -> Known.DONE
                cubes.all { it.y <= ground } && near(at, STEPS) -> Known.DONE
                cubes.count { it.from != null } * 2 > cubes.size -> Known.ONCE
                else -> Known.FAR
            }
        }
    }

    private fun near(at: Pair<Int, Int>, metres: Float): Boolean =
        walked.any { (x, z) -> hypot((x - at.first).toFloat(), (z - at.second).toFloat()) * CELL <= metres }

    private fun square(metres: Float): Int = floor(metres / CELL).toInt()
    private fun middle(square: Int): Float = (square + 0.5f) * CELL
    private fun distance(from: Spot, x: Float, y: Float, z: Float): Float = sqrt((from.x - x).sq() + (from.y - y).sq() + (from.z - z).sq())
    private fun Float.sq(): Float = this * this

    /** How differently two places see the same point, in degrees. */
    private fun apart(a: Spot, b: Spot, x: Float, y: Float, z: Float): Float {
        val (da, db) = distance(a, x, y, z) to distance(b, x, y, z)
        if (da < 0.01f || db < 0.01f) return 0f
        val cosine = ((a.x - x) * (b.x - x) + (a.y - y) * (b.y - y) + (a.z - z) * (b.z - z)) / (da * db)
        return Math.toDegrees(kotlin.math.acos(cosine.coerceIn(-1f, 1f)).toDouble()).toFloat()
    }

    companion object {
        /** The side of a square of the floor plan, in metres. */
        const val CELL = 0.5f
        private const val CUBE = 0.25f
        private const val HALF = 1 shl 20
        /** From further away than this, what a phone records of something is not enough to come close to it later. */
        private const val CLOSE = 3.5f
        private const val ANGLE = 8f
        /** The distances that a phone works out have mistakes: what is seen once may not be there. */
        private const val SURE = 3
        /** The edges of things leave cubes in the air that are never done: with these, or half of them, somebody has been there. */
        private const val ENOUGH = 3
        /** A corner or the back of a chair is not worth sending anybody back. */
        private const val WORTH = 4
        /** How far from their steps something can be and still belong to the place. */
        private const val AROUND = 5f
        private const val STEPS = 2f
        /** What they have been close to is only worth a word while it is this near, or if it is a [LOT]: somebody who just turned round. */
        private const val BESIDE = 2.5f
        private const val LOT = 12
    }
}

/**
 * Which of the [parts] to send them to: the big ones first, and those near and ahead. Once they are on their way to the
 * one around [last], another one has to be clearly better.
 */
internal fun next(parts: List<Missing>, here: Spot, aim: Aim, last: Spot?): Missing? = parts.minByOrNull { part ->
    val going = last != null && hypot(part.middle.x - last.x, part.middle.z - last.z) < 1.5f
    part.away + abs(towards(here, aim, part.middle).first) / 90 - min(part.cells, 20) / 10f - (if (going) 2f else 0f) + (if (part.once) 1f else 0f)
}

/** How far to turn to look at [spot] from [here], looking now towards [aim], in degrees. Negative to the left. And how far up it is. */
internal fun towards(here: Spot, aim: Aim, spot: Spot): Pair<Float, Float> {
    val (east, north) = spot.x - here.x to here.z - spot.z
    val up = Math.toDegrees(kotlin.math.atan2(spot.y - here.y, hypot(east, north)).toDouble()).toFloat()
    return turn(aim.yaw, degrees(kotlin.math.atan2(east, north))) to up
}
