package io.github.joseglezherrera.dentro.capture

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.os.Build
import androidx.activity.result.ActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts.PickVisualMedia
import com.getcapacitor.JSObject
import com.getcapacitor.PermissionState
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.ActivityCallback
import com.getcapacitor.annotation.CapacitorPlugin
import com.getcapacitor.annotation.Permission
import com.getcapacitor.annotation.PermissionCallback
import java.io.IOException

@CapacitorPlugin(name = "Capture", permissions = [Permission(alias = "camera", strings = [Manifest.permission.CAMERA])])
class CapturePlugin : Plugin() {
    private val recordings by lazy { Recordings(context.filesDir) }

    @PluginMethod
    fun record(call: PluginCall) {
        if (getPermissionState("camera") != PermissionState.GRANTED) {
            return requestPermissionForAlias("camera", call, "allowed")
        }
        val camera = Intent(context, CaptureActivity::class.java).putExtra(CaptureActivity.LANGUAGE, call.getString("lang"))
        startActivityForResult(call, camera, "recorded")
    }

    @PermissionCallback
    private fun allowed(call: PluginCall) {
        if (getPermissionState("camera") == PermissionState.GRANTED) record(call)
        else call.reject("The camera is not allowed", "no_camera")
    }

    @ActivityCallback
    private fun recorded(call: PluginCall?, result: ActivityResult) {
        if (call != null) execute { deliver(call, if (result.resultCode == Activity.RESULT_OK) recordings.last() else null) }
    }

    /** The new one takes the place of the one they were looking at, and of no other. */
    private fun deliver(call: PluginCall, taken: JSObject?) {
        if (taken != null) call.getString("instead")?.let(recordings::discard)
        call.resolve(answer(taken))
    }

    @PluginMethod
    fun pick(call: PluginCall) {
        val onlyVideos = PickVisualMediaRequest(PickVisualMedia.VideoOnly)
        startActivityForResult(call, PickVisualMedia().createIntent(context, onlyVideos), "picked")
    }

    @ActivityCallback
    private fun picked(call: PluginCall?, result: ActivityResult) {
        val chosen = result.data?.data
        if (call == null || chosen == null) {
            call?.resolve(answer(null))
            return
        }
        // Copied, so that it goes out like any other recording, whatever happens to the original meanwhile.
        execute {
            val copy = recordings.fresh()
            try {
                val source = context.contentResolver.openInputStream(chosen) ?: throw IOException("it cannot be opened")
                source.use { from -> copy.outputStream().use { from.copyTo(it, 1 shl 20) } }
                recordings.keep(copy, picked = true)?.let { deliver(call, it) } ?: call.reject("Not a video", "not_a_video")
            } catch (error: IOException) {
                copy.delete()
                call.reject("The video could not be copied", "no_space", error)
            }
        }
    }

    @PluginMethod
    fun kept(call: PluginCall) = call.resolve(answer(recordings.last()))

    @PluginMethod
    fun discard(call: PluginCall) {
        recordings.discard(call.getString("path")!!)
        call.resolve()
    }

    @PluginMethod
    fun save(call: PluginCall) = execute {
        try {
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) throw IOException("this Android asks for a permission first")
            recordings.copyTo(context.contentResolver, call.getString("path")!!)
            call.resolve()
        } catch (error: IOException) {
            call.reject("The video could not be saved", "not_saved", error)
        }
    }

    private fun answer(recording: JSObject?) = JSObject().apply {
        recording?.let { put("recording", it.put("poster", posterOf(it.getString("path")!!, it.getDouble("seconds")))) }
    }
}
