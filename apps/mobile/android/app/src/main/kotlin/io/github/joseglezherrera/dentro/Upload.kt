package io.github.joseglezherrera.dentro

import java.io.File
import java.io.IOException
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.ExecutionException
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicLong
import kotlin.math.min
import org.json.JSONObject

/** How a video is going. [stuck] is when nothing gets through for now. */
data class Progress(val sent: Long, val total: Long, val stuck: Boolean = false)

/**
 * Sends a video in parts, straight to the storage. A cut only costs the parts it was on: the service knows which ones
 * have arrived, so another job can go on from there, even after restarting the phone.
 */
class Upload(
    private val http: Http,
    private val video: File,
    private val tell: (Progress) -> Unit,
    private val sleep: (Long) -> Unit = Thread::sleep,
) {
    private class Part(val number: Int, val bytes: Long, val address: String)

    @Volatile private var stopped = false
    private val arrived = AtomicLong()
    private val going = ConcurrentHashMap<Int, Long>()

    fun stop() {
        stopped = true
        http.cut()
    }

    /**
     * Returns what the place looks like once everything has arrived. Throws [Refused] if the service says no, and
     * [IOException] when it has been trying for a while and nothing gets through.
     */
    fun run(): JSONObject {
        var fruitless = 0
        while (true) {
            val accepted = sendAll(insist { http.ask("POST", "/place/upload") })
            if (accepted != null) {
                // New addresses usually help. If they do not, there is no point in insisting for ever.
                fruitless = if (accepted > 0) 0 else fruitless + 1
                if (fruitless == 3) throw Stale()
                if (fruitless > 1) rest(fruitless)
                continue
            }
            try {
                return insist { http.ask("POST", "/place/upload/done") }
            } catch (no: Refused) {
                if (no.code != "incomplete") throw no
            }
        }
    }

    /** Returns null when everything has been sent, or how many parts got in before the storage turned one down. */
    private fun sendAll(plan: JSONObject): Int? {
        val missing = plan.getJSONArray("missing")
        val left = ConcurrentLinkedQueue<Part>()
        var missed = 0L
        for (i in 0 until missing.length()) {
            val part = missing.getJSONObject(i)
            left += Part(part.getInt("number"), part.getLong("bytes"), part.getString("url")).also { missed += it.bytes }
        }
        arrived.set(plan.getLong("bytes") - missed)
        going.clear()
        progress()
        val accepted = AtomicInteger()
        var refused = false
        val senders = Executors.newFixedThreadPool(TOGETHER)
        try {
            val jobs = List(TOGETHER) {
                senders.submit {
                    while (true) {
                        val part = left.poll() ?: break
                        try {
                            insist { send(part, (part.number - 1) * plan.getLong("part_bytes")) }
                            arrived.addAndGet(part.bytes)
                            accepted.incrementAndGet()
                        } catch (_: Stale) {
                            refused = true
                            left.clear()
                        } finally {
                            going -= part.number
                            progress()
                        }
                    }
                }
            }
            for (job in jobs) {
                try {
                    job.get()
                } catch (error: ExecutionException) {
                    left.clear()
                    throw error.cause!!
                }
            }
        } finally {
            senders.shutdownNow()
        }
        return if (refused) accepted.get() else null
    }

    private fun send(part: Part, from: Long) = http.put(part.address, video, from, part.bytes) { sent ->
        going[part.number] = sent
        progress()
    }

    private fun progress(stuck: Boolean = false) = tell(Progress(arrived.get() + going.values.sum(), video.length(), stuck))

    private fun <T> insist(attempt: () -> T): T {
        var failed = 0
        while (true) {
            if (stopped) throw IOException("stopped")
            try {
                return attempt()
            } catch (error: IOException) {
                if (stopped || error is Stale || ++failed == TRIES) throw error
                progress(stuck = true)
                rest(failed)
            }
        }
    }

    private fun rest(times: Int) = sleep(min(1000L shl (times - 1), 15_000))

    private companion object {
        const val TOGETHER = 3
        const val TRIES = 6
    }
}
