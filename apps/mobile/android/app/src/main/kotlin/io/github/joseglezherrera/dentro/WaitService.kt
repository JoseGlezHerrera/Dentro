package io.github.joseglezherrera.dentro

import android.app.job.JobParameters
import android.app.job.JobService
import kotlin.concurrent.thread

/** What to do with a recording once it has arrived: it is not needed, it may be needed again, or it is still too soon to tell. */
internal enum class Fate { DONE, BACK, SOON, LATER }

/** Only a place that is ready makes its recording unnecessary. Anything that is not understood is asked again. */
internal fun fate(status: String): Fate = when (status) {
    "ready" -> Fate.DONE
    "failed", "not_found" -> Fate.BACK
    "working" -> Fate.SOON
    else -> Fate.LATER
}

/** Looks from time to time at a place that is being rebuilt, and tells the person when it is over. */
class WaitService : JobService() {
    override fun onStartJob(job: JobParameters): Boolean {
        val errands = Errands(this)
        val errand = errands.of(job) ?: return false
        thread(name = "wait") {
            val status = try {
                Http(errand.site, errand.key).ask("GET", "/place").optString("status")
            } catch (no: Refused) {
                no.code
            } catch (_: Exception) {
                ""
            }
            jobFinished(job, false)
            if (errands[errand.key] == null) return@thread // they saw it by themselves meanwhile
            when (fate(status)) {
                Fate.DONE -> errands.forget(errand)
                Fate.BACK -> errands.giveBack(errand)
                Fate.SOON -> errands.await(errand, minutes = 4)
                Fate.LATER -> errands.await(errand, minutes = 15)
            }
            if (status == "ready" || status == "failed") Notices(this).news(errand, ready = status == "ready")
        }
        return true
    }

    override fun onStopJob(job: JobParameters): Boolean = true
}
