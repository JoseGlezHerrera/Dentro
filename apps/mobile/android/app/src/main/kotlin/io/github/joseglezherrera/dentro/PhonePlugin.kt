package io.github.joseglezherrera.dentro

import android.Manifest
import android.app.NotificationManager
import android.content.Intent
import android.net.ConnectivityManager
import android.os.Build
import com.getcapacitor.JSArray
import com.getcapacitor.JSObject
import com.getcapacitor.PermissionState
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import com.getcapacitor.annotation.Permission
import com.getcapacitor.annotation.PermissionCallback

/** What the pages cannot do by themselves: send with the app closed, tell when a place is ready, and share. */
@CapacitorPlugin(name = "Phone", permissions = [Permission(alias = "notices", strings = [Manifest.permission.POST_NOTIFICATIONS])])
class PhonePlugin : Plugin() {
    private val errands by lazy { Errands(context) }

    override fun load() {
        SendService.reader = { news -> notifyListeners("upload", news) }
    }

    override fun handleOnResume() = errands.resume()

    override fun handleOnDestroy() {
        SendService.reader = null
    }

    @PluginMethod
    fun about(call: PluginCall) = call.resolve(JSObject().put("site", config.getString("site")))

    /** Whether what is sent now may cost them money. */
    @PluginMethod
    fun metered(call: PluginCall) {
        val network = context.getSystemService(ConnectivityManager::class.java)
        call.resolve(JSObject().put("metered", network.isActiveNetworkMetered))
    }

    /** Whether they will see it when a place is ready. */
    @PluginMethod
    fun tells(call: PluginCall) {
        val notices = context.getSystemService(NotificationManager::class.java)
        call.resolve(JSObject().put("tells", notices.areNotificationsEnabled()))
    }

    @PluginMethod
    fun send(call: PluginCall) {
        // It goes out whatever they answer: this is only for telling them how it goes.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && getPermissionState("notices") == PermissionState.PROMPT) {
            requestPermissionForAlias("notices", call, "asked")
        } else {
            asked(call)
        }
    }

    @PermissionCallback
    private fun asked(call: PluginCall) {
        val site = config.getString("site")!!
        val (path, key, title, lang) = listOf("path", "key", "title", "lang").map { call.getString(it)!! }
        errands.start(path) { video -> Errand(key, title, lang, site, video, wifi = call.getBoolean("wifi")!!) }
        call.resolve()
    }

    /** They got tired of waiting for a wifi. */
    @PluginMethod
    fun hurry(call: PluginCall) {
        errands[call.getString("key")!!]?.takeIf { !it.sent }?.let { errands.send(it.copy(wifi = false)) }
        call.resolve()
    }

    @PluginMethod
    fun sending(call: PluginCall) {
        val uploads = JSArray()
        for (errand in errands.all().filter { !it.sent }) {
            val progress = SendService.going[errand.key] ?: Progress(0, errand.video.length())
            uploads.put(
                JSObject().put("key", errand.key).put("sent", progress.sent).put("total", progress.total)
                    .put("stuck", progress.stuck).put("wifi", errand.wifi),
            )
        }
        call.resolve(JSObject().put("uploads", uploads))
    }

    /** The person has seen how it ended, or does not want the place: there is nothing left to do for it. */
    @PluginMethod
    fun forget(call: PluginCall) {
        val key = call.getString("key")!!
        errands[key]?.let { if (call.getBoolean("failed")!!) errands.giveBack(it) else errands.forget(it) }
        Notices(context).clear(key) // it may still be there after the errand is over
        call.resolve()
    }

    @PluginMethod
    fun share(call: PluginCall) {
        val message = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, call.getString("text"))
        activity.startActivity(Intent.createChooser(message, null))
        call.resolve()
    }
}
