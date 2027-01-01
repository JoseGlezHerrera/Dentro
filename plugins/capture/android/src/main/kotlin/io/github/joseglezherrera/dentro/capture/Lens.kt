package io.github.joseglezherrera.dentro.capture

import android.media.MediaCodecInfo
import android.media.MediaCodecList
import android.media.MediaFormat
import android.os.Build
import java.io.File

/** What a camera tells whoever opened it. Always on the main thread, except for [stands]. */
internal interface Sight {
    fun ready()

    /** It could not be opened, or it stopped working. */
    fun broken(error: Exception)

    /** A frame has been looked at, and [light] is what the camera did to take it. [settled] is whether it is happy with it. */
    fun sees(at: Long, look: Look, light: Light, settled: Boolean)

    /** Where the phone is, where it points and some points of what it sees, if the camera knows. Not on the main thread. */
    fun stands(at: Long, here: Spot, aim: Aim, points: FloatArray)

    /** The recording is over, because somebody stopped it or on its own. It lasts [millis]. */
    fun ended(part: File, millis: Long)
}

/** A camera that shows what it sees and records it. */
internal interface Lens {
    fun open()
    fun close()

    /** Whether it lets somebody [hold] the exposure. */
    val holds: Boolean

    /** Keeps the exposure still, or lets it move. The colour of the light is settled the first time, and stays. */
    fun hold(locked: Boolean)
    fun record(part: File)
    fun stop()

    companion object {
        /** The service takes up to 5 minutes. */
        const val LONGEST = 285_000L
        /** HEVC takes half the space for the same picture, and half the upload. */
        const val HEVC_RATE = 10_000_000
        const val AVC_RATE = 20_000_000
    }
}

/** The chips of this phone that write video as [type] asks. Without one, it would not keep up. */
internal fun chipsFor(type: String): List<MediaCodecInfo> =
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) emptyList()
    else MediaCodecList(MediaCodecList.REGULAR_CODECS).codecInfos.filter { it.isEncoder && it.isHardwareAccelerated && type in it.supportedTypes }

/** How to write 1080p standing up, in the best way a chip of this phone can. Null if none can. */
internal fun upright(): Pair<String, MediaFormat>? {
    for ((type, rate) in listOf(MediaFormat.MIMETYPE_VIDEO_HEVC to Lens.HEVC_RATE, MediaFormat.MIMETYPE_VIDEO_AVC to Lens.AVC_RATE)) {
        val format = MediaFormat.createVideoFormat(type, 1080, 1920)
        format.setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface)
        format.setInteger(MediaFormat.KEY_BIT_RATE, rate)
        format.setInteger(MediaFormat.KEY_FRAME_RATE, 30)
        format.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1)
        chipsFor(type).firstOrNull { it.getCapabilitiesForType(type).isFormatSupported(format) }?.let { return it.name to format }
    }
    return null
}
