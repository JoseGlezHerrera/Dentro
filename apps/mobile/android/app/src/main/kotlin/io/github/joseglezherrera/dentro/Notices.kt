package io.github.joseglezherrera.dentro

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import java.util.Locale

/** What the app says when it is not on the screen. Without permission for it, Android keeps it to itself. */
class Notices(private val context: Context) {
    private val manager = context.getSystemService(NotificationManager::class.java)

    fun sending(errand: Errand, progress: Progress): Notification = build(errand, SENDING, R.string.sending, R.string.sending_how)
        .setOngoing(true)
        .setOnlyAlertOnce(true)
        .setCategory(Notification.CATEGORY_PROGRESS)
        .setProgress(1000, (progress.sent * 1000 / progress.total.coerceAtLeast(1)).toInt(), false)
        .build()

    fun news(errand: Errand, ready: Boolean) {
        val notice = if (ready) build(errand, NEWS, R.string.ready, R.string.ready_how)
        else build(errand, NEWS, R.string.failed, R.string.failed_how)
        manager.notify(errand.id, notice.setAutoCancel(true).build())
    }

    fun clear(key: String) = manager.cancel(numberOf(key))

    private fun build(errand: Errand, channel: String, title: Int, text: Int): Notification.Builder {
        val language = Configuration(context.resources.configuration).apply { setLocale(Locale.forLanguageTag(errand.lang)) }
        val words = context.createConfigurationContext(language).resources
        val quiet = channel == SENDING
        val name = words.getString(if (quiet) R.string.channel_sending else R.string.channel_news)
        val importance = if (quiet) NotificationManager.IMPORTANCE_LOW else NotificationManager.IMPORTANCE_DEFAULT
        manager.createNotificationChannel(NotificationChannel(channel, name, importance))
        val page = MainActivity.at(context, "/sitio#${errand.key}").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val open = PendingIntent.getActivity(
            context, errand.id, page, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        return Notification.Builder(context, channel)
            .setSmallIcon(R.drawable.door_small)
            .setColor(context.getColor(R.color.lamp))
            .setContentTitle(words.getString(title, errand.title))
            .setContentText(words.getString(text))
            .setContentIntent(open)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
    }

    private companion object {
        const val SENDING = "sending"
        const val NEWS = "news"
    }
}
