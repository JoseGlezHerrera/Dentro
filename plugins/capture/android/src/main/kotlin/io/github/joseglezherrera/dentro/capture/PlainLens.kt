package io.github.joseglezherrera.dentro.capture

import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraMetadata
import android.hardware.camera2.CaptureRequest
import android.hardware.camera2.CaptureResult
import android.hardware.camera2.TotalCaptureResult
import android.media.MediaFormat
import android.os.SystemClock
import android.util.Log
import android.util.Size
import androidx.annotation.OptIn
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.camera2.Camera2Config
import androidx.camera.camera2.interop.applyCamera2InteropAsync
import androidx.camera.camera2.interop.camera2Interop
import androidx.camera.core.AspectRatio
import androidx.camera.core.Camera
import androidx.camera.core.CameraInfo
import androidx.camera.core.CameraSelector
import androidx.camera.core.CameraXConfig
import androidx.camera.core.DynamicRange
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.SessionConfig
import androidx.camera.core.resolutionselector.AspectRatioStrategy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ExperimentalCameraProviderConfiguration
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.lifecycle.awaitInstance
import androidx.camera.video.FallbackStrategy
import androidx.camera.video.FileOutputOptions
import androidx.camera.video.Quality
import androidx.camera.video.QualitySelector
import androidx.camera.video.Recorder
import androidx.camera.video.Recording
import androidx.camera.video.VideoCapture
import androidx.camera.video.VideoRecordEvent
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import java.io.File
import java.util.concurrent.Executor
import kotlinx.coroutines.launch

/** Any phone's camera, through CameraX. It does not know where it is. It sleeps and wakes up with the [activity], by itself. */
internal class PlainLens(
    private val activity: AppCompatActivity,
    private val view: PreviewView,
    private val eyes: Executor,
    private val sight: Sight,
) : Lens {
    private val screen = ContextCompat.getMainExecutor(activity)
    private var opened = false
    private var camera: Camera? = null
    private var video: VideoCapture<Recorder>? = null
    private var recording: Recording? = null
    private var light = Light(null, null)
    private var settled = false
    private var looked = 0L

    override fun open() {
        if (opened) return
        opened = true
        activity.lifecycleScope.launch {
            try {
                start()
                sight.ready()
            } catch (error: Exception) {
                sight.broken(error)
            }
        }
    }

    override fun close() = Unit

    private suspend fun start() {
        onlyTheBackOne()
        val provider = ProcessCameraProvider.awaitInstance(activity)
        // A Galaxy A35 cannot give three streams at once, so the preview and the video share one. Unless both ask for the
        // shape of the video, that one is 1440 x 1080, and the best video that fits in it is 720p.
        val wide = ResolutionSelector.Builder().setAspectRatioStrategy(AspectRatioStrategy.RATIO_16_9_FALLBACK_AUTO_STRATEGY)
        val preview = Preview.Builder().setResolutionSelector(wide.build()).build()
        preview.surfaceProvider = view.surfaceProvider
        val back = provider.getCameraInfo(CameraSelector.DEFAULT_BACK_CAMERA)
        val video = VideoCapture.withOutput(recorder(back))
        val small = wide.setResolutionStrategy(ResolutionStrategy(Size(640, 360), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER))
        val analysis = ImageAnalysis.Builder().setResolutionSelector(small.build()).build().apply { setAnalyzer(eyes, ::analyse) }
        val session = SessionConfig.Builder(preview, video, analysis).camera2Interop {
            setRepeatingCaptureCallback(screen, watcher)
        }
        // A steady 30 per second also keeps the camera from using longer, blurrier exposures when there is less light.
        back.getSupportedFrameRateRanges(SessionConfig.Builder(preview, video, analysis).build())
            .filter { it.upper == 30 }.maxByOrNull { it.lower }?.let(session::setFrameRateRange)
        camera = provider.bindToLifecycle(activity, CameraSelector.DEFAULT_BACK_CAMERA, session.build())
        this.video = video
        Log.d(TAG, "It records at ${video.resolutionInfo?.resolution} and looks at ${analysis.resolutionInfo?.resolution}")
    }

    private fun recorder(back: CameraInfo): Recorder {
        val quality = QualitySelector.from(Quality.FHD, FallbackStrategy.higherQualityOrLowerThan(Quality.FHD))
        val recorder = Recorder.Builder().setQualitySelector(quality).setAspectRatio(AspectRatio.RATIO_16_9)
        val compact = Recorder.getVideoCapabilities(back, MediaFormat.MIMETYPE_VIDEO_HEVC)
        if (compact?.isQualitySupported(Quality.FHD, DynamicRange.SDR) == true && chipsFor(MediaFormat.MIMETYPE_VIDEO_HEVC).isNotEmpty()) {
            recorder.setVideoMimeType(MediaFormat.MIMETYPE_VIDEO_HEVC).setTargetVideoEncodingBitRate(Lens.HEVC_RATE)
        } else {
            recorder.setTargetVideoEncodingBitRate(Lens.AVC_RATE)
        }
        return recorder.build()
    }

    private val watcher = object : CameraCaptureSession.CaptureCallback() {
        override fun onCaptureCompleted(session: CameraCaptureSession, request: CaptureRequest, result: TotalCaptureResult) {
            light = Light(result[CaptureResult.SENSOR_SENSITIVITY], result[CaptureResult.SENSOR_EXPOSURE_TIME]?.div(1_000_000f))
            settled = settled(result)
        }
    }

    private fun analyse(image: ImageProxy) = image.use {
        val now = SystemClock.elapsedRealtime()
        if (now - looked < 100) return@use
        looked = now
        val luma = image.planes[0]
        val look = look(luma.buffer, luma.rowStride, image.width, image.height)
        screen.execute { sight.sees(now, look, light, settled) }
    }

    override val holds = true

    override fun hold(locked: Boolean) {
        camera?.cameraControl?.applyCamera2InteropAsync {
            setCaptureRequestOption(CaptureRequest.CONTROL_AE_LOCK, locked)
            setCaptureRequestOption(CaptureRequest.CONTROL_AWB_LOCK, true)
        }
    }

    /** It also ends on its own: when it reaches the limit, when the phone fills up or when a call comes in. */
    override fun record(part: File) {
        val output = FileOutputOptions.Builder(part).setDurationLimitMillis(Lens.LONGEST).build()
        recording = video!!.output.prepareRecording(activity, output).start(screen) { event ->
            if (event !is VideoRecordEvent.Finalize) return@start
            if (event.hasError()) Log.w(TAG, "The recording ended with error ${event.error}", event.cause)
            recording = null
            sight.ended(part, event.recordingStats.recordedDurationNanos / 1_000_000)
        }
    }

    override fun stop() {
        recording?.stop()
    }

    private companion object {
        const val TAG = "DentroCapture"
        var configured = false

        /** It opens sooner when it does not get every other camera ready, and it does not matter if one of them is broken. */
        @OptIn(ExperimentalCameraProviderConfiguration::class)
        fun onlyTheBackOne() {
            if (configured) return // CameraX takes it once, before it starts
            val config = CameraXConfig.Builder.fromConfig(Camera2Config.defaultConfig())
            ProcessCameraProvider.configureInstance(config.setAvailableCamerasLimiter(CameraSelector.DEFAULT_BACK_CAMERA).build())
            configured = true
        }
    }
}

/** Whether the camera is happy with the light it has. A Galaxy A35 tells how much it amplifies it, but not how long it exposes. */
private fun settled(result: TotalCaptureResult): Boolean = when (result[CaptureResult.CONTROL_AE_STATE]) {
    CameraMetadata.CONTROL_AE_STATE_SEARCHING, CameraMetadata.CONTROL_AE_STATE_INACTIVE -> false
    else -> result[CaptureResult.CONTROL_AWB_STATE] != CameraMetadata.CONTROL_AWB_STATE_SEARCHING
}
