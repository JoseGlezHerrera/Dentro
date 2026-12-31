package io.github.joseglezherrera.dentro.capture

import android.content.ContentResolver
import android.content.ContentValues
import android.media.MediaMetadataRetriever
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.annotation.RequiresApi
import com.getcapacitor.JSObject
import java.io.File
import java.io.IOException
import org.json.JSONObject

/**
 * The videos on this phone that have not been sent yet, inside [files], where no other app can see them. While one is
 * being made its name ends in .part. Once it is whole it gets a note next to it, and its own name.
 *
 * Any of them may be the only memory of a place, so they only go when somebody says so.
 */
class Recordings(files: File) {
    private val folder = File(files, "recordings").apply { mkdirs() }
    private val leaving = File(files, "sending").apply { mkdirs() }

    val room: Long get() = folder.usableSpace

    fun fresh(): File = File(folder, "${System.currentTimeMillis()}.part")

    /**
     * Gives a finished one its name, and writes down what it is like. Null if it cannot be read as a video. It is
     * [picked] if it is a copy of one of the person's own videos.
     */
    fun keep(part: File, doubt: Doubt? = null, picked: Boolean = false): JSObject? {
        val video = File(folder, "${part.nameWithoutExtension}.mp4")
        val note = JSObject().put("path", video.path).put("at", part.nameWithoutExtension.toLong()).put("bytes", part.length()).put("picked", picked)
        val reader = MediaMetadataRetriever()
        try {
            reader.setDataSource(part.path)
            fun number(key: Int): Int = reader.extractMetadata(key)?.toInt() ?: throw IllegalArgumentException("not a video")
            val sideways = number(MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION) % 180 != 0
            val across = number(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH)
            val down = number(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT)
            note.put("width", if (sideways) down else across).put("height", if (sideways) across else down)
            note.put("seconds", number(MediaMetadataRetriever.METADATA_KEY_DURATION) / 1000.0)
        } catch (_: RuntimeException) {
            part.delete()
            return null
        } finally {
            reader.release()
        }
        doubt?.let { note.put("doubt", it.name.lowercase()) }
        noteOf(video).writeText(note.toString())
        return note.takeIf { part.renameTo(video) }
    }

    /** The newest one. The others wait for their turn. What was left half made does go, when it is clear that nobody is making it. */
    fun last(): JSObject? {
        val files = folder.listFiles().orEmpty()
        val hourAgo = System.currentTimeMillis() - 3_600_000
        files.filter { it.extension == "part" && it.lastModified() < hourAgo }.forEach { it.delete() }
        val video = files.filter { it.extension == "mp4" }.maxByOrNull { it.name } ?: return null
        return try {
            JSObject(noteOf(video).readText())
        } catch (_: Exception) {
            keep(video) // the phone went off while it was being written down: looked at again
        }
    }

    /** The person does not want it. */
    fun discard(path: String) = remove(mine(path))

    /** Where a recording will be while it is sent. */
    fun wayOut(path: String): File = File(leaving, mine(path).name)

    /** Hands a recording over to whoever sends it. */
    fun release(path: String): File = move(mine(path), leaving)

    fun takeBack(video: File): File = move(video, folder)

    /** Pages name recordings by their path, and a path could be of anything else. */
    private fun mine(path: String): File {
        val video = File(path).canonicalFile
        require(video.parentFile == folder.canonicalFile && video.extension == "mp4") { "not one of the recordings" }
        return video
    }

    /** Leaves a copy where the person keeps their own videos. From Android 10 on, that needs no permission. */
    @RequiresApi(Build.VERSION_CODES.Q)
    fun copyTo(resolver: ContentResolver, path: String) {
        val video = mine(path)
        val details = ContentValues().apply {
            put(MediaStore.Video.Media.DISPLAY_NAME, "Dentro ${video.name}")
            put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
            put(MediaStore.Video.Media.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/Dentro")
            put(MediaStore.Video.Media.IS_PENDING, 1)
        }
        val copy = resolver.insert(MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY), details)
            ?: throw IOException("the gallery does not take it")
        try {
            resolver.openOutputStream(copy)!!.use { to -> video.inputStream().use { it.copyTo(to, 1 shl 20) } }
            resolver.update(copy, ContentValues().apply { put(MediaStore.Video.Media.IS_PENDING, 0) }, null, null)
        } catch (error: IOException) {
            resolver.delete(copy, null, null)
            throw error
        }
    }

    private fun move(video: File, to: File): File {
        val moved = File(to, video.name)
        val note = JSONObject(noteOf(video).readText()).put("path", moved.path)
        noteOf(moved).writeText(note.toString())
        check(video.renameTo(moved)) { "the recording could not be moved" }
        noteOf(video).delete()
        return moved
    }

    /** The video and its note. */
    fun remove(video: File) {
        video.delete()
        noteOf(video).delete()
    }

    private fun noteOf(video: File) = File(video.path + ".json")
}
