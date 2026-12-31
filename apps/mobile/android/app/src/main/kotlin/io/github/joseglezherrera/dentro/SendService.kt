package io.github.joseglezherrera.dentro

import android.app.NotificationManager
import android.app.job.JobParameters
import android.app.job.JobService
import android.os.Build
import android.os.SystemClock
import com.getcapacitor.JSObject
import java.util.concurrent.ConcurrentHashMap
import kotlin.concurrent.thread

/** Sends a video, even with the app closed. If it is cut short, Android calls it again when there is a network. */
class SendService : JobService() {
    private val uploads = ConcurrentHashMap<Int, Upload>()

    override fun onStartJob(job: JobParameters): Boolean {
        val errands = Errands(this)
        val errand = errands.of(job) ?: return false
        val notices = Notices(this)
        notify(job, notices, errand, Progress(0, errand.video.length()))
        var told = 0L
        val upload = Upload(Http(errand.site, errand.key), errand.video, { progress ->
            val now = SystemClock.elapsedRealtime()
            if (now - told > 300 || progress.stuck || progress.sent == progress.total) {
                told = now
                tell(errand, progress)
                notify(job, notices, errand, progress)
            }
        })
        uploads[job.jobId] = upload
        thread(name = "send") {
            var again = false
            try {
                val place = upload.run()
                errands.await(errand, minutes = 8)
                post(errand, JSObject().put("place", place))
            } catch (no: Refused) {
                if (no.code == "not_uploading") { // it had arrived before, and the app was cut short before writing it down
                    errands.await(errand, minutes = 8)
                } else {
                    errands.giveBack(errand)
                    notices.news(errand, ready = false)
                }
                post(errand, JSObject().put("error", no.code).put("facts", no.facts))
            } catch (_: Exception) { // no network, or an answer that makes no sense: the video is here, and there is more time
                again = errands[errand.key] != null
            }
            going -= errand.key
            uploads.remove(job.jobId, upload) // and not the one that may have taken over from it
            jobFinished(job, again)
        }
        return true
    }

    override fun onStopJob(job: JobParameters): Boolean {
        uploads.remove(job.jobId)?.stop()
        val errand = Errands(this).of(job) ?: return false
        going[errand.key]?.let { tell(errand, it.copy(stuck = true)) }
        return true
    }

    /** From Android 14 the job owns its notification, and has to have one. Before, it is only for the person to see. */
    private fun notify(job: JobParameters, notices: Notices, errand: Errand, progress: Progress) {
        val notice = notices.sending(errand, progress)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            setNotification(job, errand.id, notice, JOB_END_NOTIFICATION_POLICY_REMOVE)
        } else if (progress.sent < progress.total) {
            getSystemService(NotificationManager::class.java).notify(errand.id, notice)
        } else {
            getSystemService(NotificationManager::class.java).cancel(errand.id)
        }
    }

    companion object {
        /** What is going out right now, by the key of its place, for when the pages open halfway through. */
        val going = ConcurrentHashMap<String, Progress>()

        /** The pages, when they are open. */
        @Volatile var reader: ((JSObject) -> Unit)? = null

        private fun tell(errand: Errand, progress: Progress) {
            going[errand.key] = progress
            post(errand, JSObject().put("sent", progress.sent).put("total", progress.total).put("stuck", progress.stuck))
        }

        private fun post(errand: Errand, news: JSObject) = reader?.invoke(news.put("key", errand.key))
    }
}
