package io.github.joseglezherrera.dentro

import java.io.File
import java.io.IOException
import java.io.RandomAccessFile
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.ConcurrentHashMap
import kotlin.math.min
import org.json.JSONException
import org.json.JSONObject

/** The service said no. Asking again would not help. */
class Refused(val code: String, val facts: JSONObject) : Exception(code)

/** The storage turned an address down. They do not last for ever: a fresh one usually works. */
class Stale : IOException("the storage turned the address down")

/** The two places the app talks to: the service, with the key of a place, and the storage, with the addresses it is given. */
class Http(private val site: String, private val key: String) {
    private val going = ConcurrentHashMap.newKeySet<HttpURLConnection>()
    @Volatile private var over = false

    fun ask(method: String, path: String): JSONObject = connect("$site/api$path") {
        requestMethod = method
        setRequestProperty("Authorization", "Bearer $key")
        if (method == "POST") {
            doOutput = true
            setFixedLengthStreamingMode(0)
            outputStream.close()
        }
        stillOn()
        val status = responseCode
        val body = (if (status < 400) inputStream else errorStream)?.bufferedReader()?.use { it.readText() }.orEmpty()
        val answer = try {
            JSONObject(body)
        } catch (_: JSONException) {
            throw IOException("a strange answer, with status $status")
        }
        if (status >= 500) throw IOException("the service failed with status $status")
        if (status >= 400) throw Refused(answer.opt("error") as? String ?: throw IOException("that was not the service, with status $status"), answer)
        answer
    }

    /** Sends a piece of the video, telling how much of it has gone out. */
    fun put(address: String, video: File, from: Long, bytes: Long, sent: (Long) -> Unit): Unit = connect(address) {
        requestMethod = "PUT"
        doOutput = true
        setRequestProperty("Content-Type", "application/octet-stream")
        setFixedLengthStreamingMode(bytes)
        RandomAccessFile(video, "r").use { file ->
            file.seek(from)
            val piece = ByteArray(1 shl 16)
            var gone = 0L
            outputStream.use { out ->
                while (gone < bytes) {
                    stillOn()
                    val read = file.read(piece, 0, min(piece.size.toLong(), bytes - gone).toInt())
                    if (read < 0) throw IOException("the video is shorter than it was")
                    out.write(piece, 0, read)
                    gone += read
                    sent(gone)
                }
            }
        }
        stillOn()
        val status = responseCode
        if (status >= 500) throw IOException("the storage failed with status $status")
        if (status >= 300) throw Stale()
    }

    /** Cuts whatever is going on, for good. */
    fun cut() {
        over = true
        going.forEach { runCatching { it.disconnect() } }
    }

    /** Cutting does nothing to a connection that has not started yet, so each one also looks for itself. */
    private fun stillOn() {
        if (over) throw IOException("cut")
    }

    private fun <T> connect(address: String, talk: HttpURLConnection.() -> T): T {
        val connection = URL(address).openConnection() as HttpURLConnection
        connection.connectTimeout = 15_000
        connection.readTimeout = 60_000
        connection.instanceFollowRedirects = false // the key is for the service, and for nobody it may point at
        connection.useCaches = false
        going += connection
        try {
            return connection.talk()
        } catch (error: RuntimeException) {
            // They are not made to be cut from another thread: when that catches them halfway, they fail in any way.
            throw if (over) IOException("cut", error) else error
        } finally {
            going -= connection
            runCatching { connection.disconnect() }
        }
    }
}
