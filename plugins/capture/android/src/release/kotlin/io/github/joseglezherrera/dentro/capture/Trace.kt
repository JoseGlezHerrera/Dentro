package io.github.joseglezherrera.dentro.capture

import java.io.File

/** Nothing of what the camera knows of a place is kept. See the one for developers. */
@Suppress("UNUSED_PARAMETER")
internal object Trace {
    fun plain(files: File): Boolean = false

    fun start(files: File) = Unit

    fun add(here: Spot, aim: Aim, points: FloatArray) = Unit
}
