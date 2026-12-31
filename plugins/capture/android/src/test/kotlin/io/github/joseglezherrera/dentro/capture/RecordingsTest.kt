package io.github.joseglezherrera.dentro.capture

import java.io.File
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class RecordingsTest {
    @get:Rule val phone = TemporaryFolder()
    private val recordings by lazy { Recordings(phone.root) }

    /** What the camera leaves when it ends well. */
    private fun recorded(at: Int): String {
        val video = File(phone.root, "recordings/$at.mp4").apply { parentFile!!.mkdirs() }
        video.writeText("video $at")
        File(video.path + ".json").writeText(JSONObject().put("path", video.path).put("at", at).toString())
        return video.path
    }
    private fun offered(): Int? = recordings.last()?.getInt("at")

    @Test
    fun `none is lost, however many there are and whatever happens to the others`() {
        val (kitchen, workshop) = listOf(recorded(1), recorded(2))
        assertEquals(2, offered())
        val leaving = recordings.release(workshop)
        assertEquals(1, offered())
        assertEquals("video 2", leaving.readText())
        recorded(3)
        val back = recordings.takeBack(leaving)
        recordings.discard(recordings.last()!!.getString("path")!!)
        assertEquals(2, offered())
        assertEquals(back.path, recordings.last()!!.getString("path"))
        recordings.discard(workshop)
        assertEquals(1, offered())
        assertEquals("video 1", File(kitchen).readText())
        recordings.discard(kitchen)
        assertNull(offered())
        assertEquals(0, File(phone.root, "recordings").list()!!.size)
    }

    @Test
    fun `it is known where a video will be before moving it`() {
        val path = recorded(1)
        val way = recordings.wayOut(path)
        assertTrue(File(path).exists() && !way.exists())
        assertEquals(way, recordings.release(path))
        assertFalse(File(path).exists())
    }

    @Test
    fun `a page cannot name anything else`() {
        val leaving = recordings.release(recorded(1))
        val diary = phone.newFile("diary.mp4")
        for (path in listOf(leaving.path, diary.path, "${phone.root}/recordings/../diary.mp4", "${phone.root}/recordings/1.mp4.json", "/etc/hosts")) {
            assertThrows(path, IllegalArgumentException::class.java) { recordings.discard(path) }
            assertThrows(path, IllegalArgumentException::class.java) { recordings.release(path) }
        }
        assertTrue(leaving.exists() && diary.exists())
    }

    @Test
    fun `what was left half made goes, but not while it is being made`() {
        val (making, left) = listOf("5.part", "4.part").map { File(phone.root, "recordings/$it").apply { parentFile!!.mkdirs() } }
        making.writeText("...")
        left.writeText("...")
        left.setLastModified(System.currentTimeMillis() - 7_200_000)
        assertNull(offered())
        assertTrue(making.exists())
        assertFalse(left.exists())
    }
}
