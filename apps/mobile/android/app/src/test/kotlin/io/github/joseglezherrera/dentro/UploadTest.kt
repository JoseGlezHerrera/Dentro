package io.github.joseglezherrera.dentro

import java.io.File
import java.io.IOException
import java.util.Collections
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import mockwebserver3.SocketEffect
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

private const val PART = 200_000L

/** A service and a storage as Dentro's are: one says what is missing, and the other keeps what arrives. */
class UploadTest {
    @get:Rule val folder = TemporaryFolder()

    private val server = MockWebServer()
    private val bytes = ByteArray(900_001) { (it * 31 % 251).toByte() }
    private val video: File by lazy { folder.newFile("video.mp4").apply { writeBytes(bytes) } }
    private val arrived = ConcurrentHashMap<Int, ByteArray>()
    private val asked = ConcurrentLinkedQueue<String>()
    private val waits = Collections.synchronizedList(mutableListOf<Long>())
    /** What goes wrong, in order: for the service and for the storage. */
    private val serviceTrouble = ConcurrentLinkedQueue<MockResponse>()
    private val storageTrouble = ConcurrentLinkedQueue<MockResponse>()

    @Before
    fun start() {
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                val path = request.url.encodedPath
                asked += "${request.method} $path"
                if (path.startsWith("/files/")) {
                    storageTrouble.poll()?.let { return it }
                    arrived[path.removePrefix("/files/").toInt()] = request.body!!.toByteArray()
                    return MockResponse(code = 200)
                }
                assertEquals("Bearer the-key", request.headers["Authorization"])
                serviceTrouble.poll()?.let { return it }
                val sizes = (1..5).associateWith { if (it < 5) PART else bytes.size - 4 * PART }
                val missing = sizes.filter { (number, size) -> arrived[number]?.size?.toLong() != size }
                return when (path) {
                    "/api/place/upload" -> json(
                        """{"bytes": ${bytes.size}, "part_bytes": $PART, "missing": [${
                            missing.map { (number, size) -> """{"number": $number, "bytes": $size, "url": "${server.url("/files/$number")}"}""" }.joinToString()
                        }]}""",
                    )
                    "/api/place/upload/done" ->
                        if (missing.isEmpty()) json("""{"status": "queued"}""") else json("""{"error": "incomplete"}""", 409)
                    else -> json("""{"error": "not_found"}""", 404)
                }
            }
        }
        server.start()
    }

    @After fun stop() = server.close()

    private fun json(text: String, code: Int = 200) = MockResponse(code = code, body = text)

    private fun upload(tell: (Progress) -> Unit = {}): Upload =
        Upload(Http(server.url("/").toString().removeSuffix("/"), "the-key"), video, tell) { waits += it }

    private fun assertWhole() = assertArrayEquals(bytes, (1..5).map { arrived.getValue(it) }.reduce(ByteArray::plus))

    @Test
    fun `sends every part once`() {
        val told = Collections.synchronizedList(mutableListOf<Progress>())
        assertEquals("queued", upload { told += it }.run().getString("status"))
        assertWhole()
        assertEquals(5, asked.count { it.startsWith("PUT") })
        assertEquals(Progress(900_001, 900_001), told.last())
        assertTrue(waits.isEmpty())
    }

    @Test
    fun `a cut costs only the part it was on`() {
        repeat(2) { storageTrouble += MockResponse.Builder().onResponseStart(SocketEffect.CloseSocket()).build() }
        storageTrouble += MockResponse(code = 503)
        serviceTrouble += MockResponse(code = 502, body = "<html>")
        var stuck = false
        upload { stuck = stuck || it.stuck }.run()
        assertWhole()
        assertTrue(stuck)
        assertEquals(5 + 3, asked.count { it.startsWith("PUT") })
        assertEquals(1 + 1, asked.count { it == "POST /api/place/upload" })
    }

    @Test
    fun `only the service can say no`() {
        // What the wall in front of it answers to somebody who asks too much, and what a hotel's wifi says.
        serviceTrouble += json("""{"error": {"code": "429", "message": "Too Many Requests"}}""", 429)
        serviceTrouble += json("""{"message": "Forbidden"}""", 403)
        serviceTrouble += MockResponse(code = 302, body = "", headers = okhttp3.Headers.headersOf("Location", "https://hotel.example/"))
        upload().run()
        assertWhole()
        assertEquals(3, waits.size)
    }

    @Test
    fun `sends again what the storage says it has and does not`() {
        storageTrouble += MockResponse(code = 200) // and it keeps nothing
        upload().run()
        assertWhole()
        assertEquals(2, asked.count { it == "POST /api/place/upload/done" })
    }

    @Test
    fun `goes on where another job left it`() {
        arrived[1] = bytes.copyOfRange(0, PART.toInt())
        arrived[4] = bytes.copyOfRange(3 * PART.toInt(), 4 * PART.toInt())
        val told = Collections.synchronizedList(mutableListOf<Progress>())
        upload { told += it }.run()
        assertWhole()
        assertEquals(listOf(2, 3, 5), asked.filter { it.startsWith("PUT") }.map { it.takeLast(1).toInt() }.sorted())
        assertEquals(2 * PART, told.first().sent)
    }

    @Test
    fun `asks for new addresses when they expire`() {
        repeat(3) { storageTrouble += MockResponse(code = 403) }
        upload().run()
        assertWhole()
        assertTrue(asked.count { it == "POST /api/place/upload" } >= 2)
    }

    @Test
    fun `leaves it for later when nothing gets through`() {
        repeat(40) { storageTrouble += MockResponse(code = 403) }
        assertThrows(IOException::class.java) { upload().run() }
        serviceTrouble += List(6) { MockResponse(code = 500, body = "{}") }
        storageTrouble.clear()
        waits.clear()
        assertThrows(IOException::class.java) { upload().run() }
        assertEquals(listOf(1000L, 2000L, 4000L, 8000L, 15_000L), waits)
    }

    @Test
    fun `does not insist when the service says no`() {
        serviceTrouble += json("""{"error": "upload_lost", "again_at": "tomorrow"}""", 410)
        val no = assertThrows(Refused::class.java) { upload().run() }
        assertEquals("upload_lost", no.code)
        assertEquals("tomorrow", no.facts.getString("again_at"))
        assertEquals(1, asked.size)
    }

    @Test
    fun `stops when it is told to, whatever it is doing`() {
        repeat(100) { round ->
            arrived.clear()
            val left = AtomicInteger(1 + round % 12)
            lateinit var upload: Upload
            upload = upload {
                // The one that stops it waits, or everything could have arrived by then. The other two go on meanwhile.
                if (left.decrementAndGet() == 0) thread { upload.stop() }.join()
            }
            assertThrows(IOException::class.java) { upload.run() }
        }
        assertTrue(asked.none { it.endsWith("/done") })
    }

    @Test
    fun `never takes the key anywhere else`() {
        val elsewhere = MockWebServer().apply { start() }
        serviceTrouble += List(6) { MockResponse.Builder().code(302).addHeader("Location", elsewhere.url("/")).build() }
        assertThrows(IOException::class.java) { upload().run() }
        assertEquals(0, elsewhere.requestCount)
        elsewhere.close()
    }
}

class ErrandTest {
    @Test
    fun `a recording is only thrown away when its place is ready`() {
        assertEquals(Fate.DONE, fate("ready"))
        assertEquals(listOf(Fate.BACK, Fate.BACK), listOf("failed", "not_found").map(::fate))
        for (status in listOf("", "queued", "uploading", "working", "deleting", "no_key", "something new")) {
            assertTrue(status, fate(status) in listOf(Fate.SOON, Fate.LATER))
        }
    }

    @Test
    fun `survives being written down`() {
        val errand = Errand("k".repeat(43), "La cocina de «mamá»", "es", "https://example.org", File("/data/1.mp4"), wifi = true)
        assertEquals(errand, Errand.read(errand.write()))
        val waiting = errand.copy(sent = true, wifi = false)
        assertEquals(waiting, Errand.read(waiting.write()))
        assertTrue(errand.job != waiting.job)
        assertEquals(JSONObject(errand.write()).getString("title"), errand.title)
    }
}
