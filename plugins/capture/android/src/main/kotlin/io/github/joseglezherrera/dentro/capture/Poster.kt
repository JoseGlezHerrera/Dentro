package io.github.joseglezherrera.dentro.capture

import android.graphics.Bitmap
import android.media.MediaMetadataRetriever
import android.util.Base64
import java.io.ByteArrayOutputStream
import kotlin.math.max

/**
 * A small picture that tells which video it is, as an address for a page. It is from half way round the first lap, the one
 * that looks ahead: they often begin in front of a wall. Null if there is no way: nothing depends on it.
 */
fun posterOf(path: String, seconds: Double): String? = runCatching {
    val reader = MediaMetadataRetriever()
    try {
        reader.setDataSource(path)
        reader.getFrameAtTime((seconds / 6 * 1_000_000).toLong())?.let(::draw)
    } finally {
        reader.release()
    }
}.getOrNull()

private fun draw(frame: Bitmap): String {
    val scale = 480f / max(frame.width, frame.height)
    val small = Bitmap.createScaledBitmap(frame, (frame.width * scale).toInt(), (frame.height * scale).toInt(), true)
    val picture = ByteArrayOutputStream().also { small.compress(Bitmap.CompressFormat.JPEG, 75, it) }
    return "data:image/jpeg;base64," + Base64.encodeToString(picture.toByteArray(), Base64.NO_WRAP)
}
