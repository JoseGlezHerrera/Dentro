package io.github.joseglezherrera.dentro

import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.os.Build
import android.os.PersistableBundle
import androidx.core.content.edit
import io.github.joseglezherrera.dentro.capture.Recordings
import java.io.File
import org.json.JSONObject

/** Something being done for a place while nobody is looking: sending its video and, once it is [sent], waiting until it is ready. */
data class Errand(
    val key: String,
    val title: String,
    val lang: String,
    val site: String,
    /** It stays on the phone until the place is ready. If something goes wrong, there may be no other of a place that is gone. */
    val video: File,
    val sent: Boolean = false,
    /** They would rather not spend their mobile data on it. */
    val wifi: Boolean = false,
) {
    /** One per place. Sending and waiting are two jobs, and Android would stop the one if the other had its number. */
    val id: Int get() = numberOf(key)
    val job: Int get() = if (sent) id + 1 else id

    fun write(): String = JSONObject()
        .put("key", key).put("title", title).put("lang", lang).put("site", site).put("video", video.path).put("sent", sent).put("wifi", wifi)
        .toString()

    companion object {
        fun read(text: String): Errand = JSONObject(text).run {
            fun words(name: String) = getString(name)
            Errand(words("key"), words("title"), words("lang"), words("site"), File(words("video")), getBoolean("sent"), getBoolean("wifi"))
        }
    }
}

/** Android tells jobs and notices apart by a number. */
fun numberOf(key: String): Int = key.hashCode()

/** The errands of this phone, written down so that they survive closing the app and restarting the phone. */
class Errands(private val context: Context) {
    private val notes = context.getSharedPreferences("errands", Context.MODE_PRIVATE)
    private val jobs = context.getSystemService(JobScheduler::class.java)
    private val recordings = Recordings(context.filesDir)

    operator fun get(key: String): Errand? = notes.getString(key, null)?.let(Errand::read)

    fun all(): List<Errand> = notes.all.values.map { Errand.read(it as String) }

    fun of(job: JobParameters): Errand? = job.extras.getString("key")?.let { this[it] }

    /** Begins with the recording at [path]. Written down before moving it, so that whatever cuts this short, it is not lost. */
    fun start(path: String, about: (File) -> Errand) {
        val errand = about(recordings.wayOut(path))
        write(errand)
        recordings.release(path)
        send(errand)
    }

    fun send(errand: Errand) {
        write(errand)
        val bytes = errand.video.length()
        fun job() = job(errand, SendService::class.java)
            .setRequiredNetworkType(if (errand.wifi) JobInfo.NETWORK_TYPE_UNMETERED else JobInfo.NETWORK_TYPE_ANY)
            .apply { if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) setEstimatedNetworkBytes(100_000, bytes) }
        // Started by the person, it can take as long as it needs. Android only allows it while they are looking.
        val theirs = Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE &&
            jobs.schedule(job().setUserInitiated(true).build()) == JobScheduler.RESULT_SUCCESS
        if (!theirs) jobs.schedule(job().build())
    }

    /** The video has arrived. Now there is only the place to wait for. */
    fun await(errand: Errand, minutes: Long) {
        val waiting = errand.copy(sent = true)
        write(waiting)
        val job = job(waiting, WaitService::class.java).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
        jobs.schedule(job.setMinimumLatency(minutes * 60_000).build())
    }

    /** It did not work out. The recording goes back to where it was, and can be sent again. */
    fun giveBack(errand: Errand) {
        if (errand.video.exists()) recordings.takeBack(errand.video)
        end(errand)
    }

    /** The place is ready, or nobody wants it: the phone does not keep the recording. */
    fun forget(errand: Errand) {
        recordings.remove(errand.video)
        end(errand)
    }

    private fun end(errand: Errand) {
        jobs.cancel(errand.job)
        notes.edit { remove(errand.key) }
    }

    /** Goes on with what was cut short: the phone was restarted, or the person stopped the app. */
    fun resume() {
        for (errand in all()) {
            if (jobs.getPendingJob(errand.job) != null) continue
            when {
                errand.sent -> await(errand, minutes = 0)
                errand.video.exists() -> send(errand)
                else -> end(errand) // it was cut short before moving the video, or this came from another phone without it
            }
        }
    }

    private fun write(errand: Errand) = notes.edit(commit = true) { putString(errand.key, errand.write()) }

    private fun job(errand: Errand, service: Class<out JobService>) =
        JobInfo.Builder(errand.job, ComponentName(context, service))
            .setExtras(PersistableBundle().apply { putString("key", errand.key) })
            .setPersisted(true)
}
