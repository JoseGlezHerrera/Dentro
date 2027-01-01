package io.github.joseglezherrera.dentro.capture

import java.io.DataOutputStream
import java.io.File

/** Only in the version for developers: what the last recording knew of the place, to try other ways of deciding what is missing. */
internal object Trace {
    private var out: DataOutputStream? = null

    /** To compare both cameras on the same phone: with a file called "plain", it uses the one that does not know where it is. */
    fun plain(files: File): Boolean = File(files, "plain").exists()

    @Synchronized
    fun start(files: File) {
        out?.close()
        out = DataOutputStream(File(files, "trace.bin").outputStream().buffered(1 shl 16))
    }

    @Synchronized
    fun add(here: Spot, aim: Aim, points: FloatArray) {
        val out = out ?: return
        for (value in floatArrayOf(here.x, here.y, here.z, aim.yaw, aim.pitch)) out.writeFloat(value)
        out.writeInt(points.size)
        points.forEach(out::writeFloat)
        out.flush()
    }
}
