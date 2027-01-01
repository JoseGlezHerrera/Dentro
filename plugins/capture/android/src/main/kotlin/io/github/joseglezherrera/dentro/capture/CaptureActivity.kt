package io.github.joseglezherrera.dentro.capture

import android.content.res.Configuration
import android.content.res.Resources
import android.graphics.Color
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraMetadata
import android.hardware.camera2.CaptureRequest
import android.hardware.camera2.CaptureResult
import android.hardware.camera2.TotalCaptureResult
import android.media.MediaCodecList
import android.media.MediaFormat
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.util.Log
import android.util.Range
import android.util.Size
import android.view.HapticFeedbackConstants
import android.view.View
import android.view.WindowManager
import androidx.activity.SystemBarStyle
import androidx.activity.addCallback
import androidx.activity.enableEdgeToEdge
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
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.isVisible
import androidx.core.view.updatePadding
import androidx.lifecycle.lifecycleScope
import io.github.joseglezherrera.dentro.capture.databinding.CaptureBinding
import java.io.File
import java.util.Locale
import java.util.concurrent.Executors
import kotlin.math.min
import kotlin.math.sqrt
import kotlinx.coroutines.launch

/** The camera, saying one thing at a time. It ends with a whole video in [Recordings], or with nothing. */
class CaptureActivity : AppCompatActivity(), SensorEventListener {
    private val views by lazy { CaptureBinding.inflate(layoutInflater) }
    private val recordings by lazy { Recordings(filesDir) }
    private val sensors by lazy { getSystemService(SensorManager::class.java) }
    private val screen by lazy { ContextCompat.getMainExecutor(this) }
    private val eyes = Executors.newSingleThreadExecutor()
    private val exposure = Exposure()

    private var camera: Camera? = null
    private var video: VideoCapture<Recorder>? = null
    private var recording: Recording? = null
    private var guide: Guide? = null
    private var started = 0L
    private var wanted = true
    private var trouble: Int? = R.string.capture_opening

    private var aim = Aim(0f, 0f, 0f)
    private var look = Look(0f, 0f)
    private var gloomy = false
    private var iso: Int? = null
    private var settled = false
    private var said: Say? = null
    private var noted = -1L
    @Volatile private var looked = 0L

    /** The language of the page that opened the camera, which may not be the phone's. */
    private val words: Resources by lazy {
        val language = Locale.forLanguageTag(intent.getStringExtra(LANGUAGE) ?: "es")
        createConfigurationContext(Configuration(resources.configuration).apply { setLocale(language) }).resources
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val bars = SystemBarStyle.dark(Color.TRANSPARENT)
        enableEdgeToEdge(bars, bars)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setContentView(views.root)
        ViewCompat.setOnApplyWindowInsetsListener(views.safe) { safe, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            safe.updatePadding(bars.left, bars.top, bars.right, bars.bottom)
            insets
        }
        views.leave.text = words.getString(R.string.capture_leave)
        views.leave.setOnClickListener { finish() }
        views.goOn.text = words.getString(R.string.capture_go_on)
        views.goOn.setOnClickListener { views.panel.isVisible = false }
        views.button.setOnClickListener { press() }
        onBackPressedDispatcher.addCallback(this) { if (recording == null) finish() else press() }
        show()
        lifecycleScope.launch { open() }
    }

    override fun onResume() {
        super.onResume()
        val rotation = sensors.getDefaultSensor(Sensor.TYPE_GAME_ROTATION_VECTOR) ?: sensors.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR)
        for (sensor in listOfNotNull(rotation, sensors.getDefaultSensor(Sensor.TYPE_GYROSCOPE))) {
            sensors.registerListener(this, sensor, SensorManager.SENSOR_DELAY_GAME)
        }
    }

    override fun onPause() {
        super.onPause()
        sensors.unregisterListener(this)
    }

    override fun onDestroy() {
        super.onDestroy()
        eyes.shutdown()
    }

    private suspend fun open() {
        try {
            onlyTheBackOne()
            val provider = ProcessCameraProvider.awaitInstance(this)
            // A Galaxy A35 cannot give three streams at once, so the preview and the video share one. Unless both ask for the
            // shape of the video, that one is 1440 x 1080, and the best video that fits in it is 720p.
            val wide = ResolutionSelector.Builder().setAspectRatioStrategy(AspectRatioStrategy.RATIO_16_9_FALLBACK_AUTO_STRATEGY)
            val preview = Preview.Builder().setResolutionSelector(wide.build()).build()
            preview.surfaceProvider = views.preview.surfaceProvider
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
            camera = provider.bindToLifecycle(this, CameraSelector.DEFAULT_BACK_CAMERA, session.build())
            this.video = video
            trouble = null
            Log.d(TAG, "It records at ${video.resolutionInfo?.resolution} and looks at ${analysis.resolutionInfo?.resolution}")
        } catch (error: Exception) {
            Log.e(TAG, "The camera could not be opened", error)
            trouble = R.string.capture_no_camera
        }
        show()
    }

    /** HEVC takes half the space for the same picture, and half the upload. Only a phone with a chip for it keeps up. */
    private fun recorder(back: CameraInfo): Recorder {
        val quality = QualitySelector.from(Quality.FHD, FallbackStrategy.higherQualityOrLowerThan(Quality.FHD))
        val recorder = Recorder.Builder().setQualitySelector(quality).setAspectRatio(AspectRatio.RATIO_16_9)
        val compact = Recorder.getVideoCapabilities(back, MediaFormat.MIMETYPE_VIDEO_HEVC)
        if (compact?.isQualitySupported(Quality.FHD, DynamicRange.SDR) == true && hasChipFor(MediaFormat.MIMETYPE_VIDEO_HEVC)) {
            recorder.setVideoMimeType(MediaFormat.MIMETYPE_VIDEO_HEVC).setTargetVideoEncodingBitRate(10_000_000)
        } else {
            recorder.setTargetVideoEncodingBitRate(20_000_000)
        }
        return recorder.build()
    }

    private fun hasChipFor(format: String): Boolean = Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q &&
        MediaCodecList(MediaCodecList.REGULAR_CODECS).codecInfos.any { it.isEncoder && it.isHardwareAccelerated && format in it.supportedTypes }

    /** What the camera says about each frame. A Galaxy A35 tells how much it amplifies the light, but not how long it exposes. */
    private val watcher = object : CameraCaptureSession.CaptureCallback() {
        override fun onCaptureCompleted(session: CameraCaptureSession, request: CaptureRequest, result: TotalCaptureResult) {
            iso = result[CaptureResult.SENSOR_SENSITIVITY]
            settled = when (result[CaptureResult.CONTROL_AE_STATE]) {
                CameraMetadata.CONTROL_AE_STATE_SEARCHING, CameraMetadata.CONTROL_AE_STATE_INACTIVE -> false
                else -> result[CaptureResult.CONTROL_AWB_STATE] != CameraMetadata.CONTROL_AWB_STATE_SEARCHING
            }
        }
    }

    private fun analyse(image: ImageProxy) = image.use {
        val now = SystemClock.elapsedRealtime()
        if (now - looked < 100) return@use
        looked = now
        val luma = image.planes[0]
        val look = look(luma.buffer, luma.rowStride, image.width, image.height)
        runOnUiThread { sees(now, look) }
    }

    private fun sees(at: Long, look: Look) {
        this.look = look
        gloomy = gloomy(look.brightness, iso)
        guide?.sees(at, look, iso)
        if (guide != null && exposure.sees(at, look.brightness, settled && !gloomy)) hold(exposure.locked)
        show()
    }

    /** The colour of the light is settled once, at the beginning. The exposure can move again if it has to. */
    private fun hold(locked: Boolean) {
        Log.d(TAG, "The exposure ${if (locked) "stays as it is" else "can move"}, with brightness ${look.brightness} and ISO $iso")
        camera?.cameraControl?.applyCamera2InteropAsync {
            setCaptureRequestOption(CaptureRequest.CONTROL_AE_LOCK, locked)
            setCaptureRequestOption(CaptureRequest.CONTROL_AWB_LOCK, true)
        }
    }

    override fun onSensorChanged(event: SensorEvent) {
        if (event.sensor.type != Sensor.TYPE_GYROSCOPE) {
            aim = aim(event.values)
            return
        }
        val (x, y, z) = event.values
        guide?.moves(SystemClock.elapsedRealtime(), aim, degrees(sqrt(x * x + y * y + z * z)))
    }

    override fun onAccuracyChanged(sensor: Sensor, accuracy: Int) = Unit

    private fun press() {
        val guide = guide
        val now = SystemClock.elapsedRealtime()
        when {
            guide == null -> start()
            now - started < SHORTEST -> ask(R.string.capture_too_short, R.string.capture_throw_away) {
                wanted = false
                recording?.stop()
            }
            guide.tooSoon(now) -> ask(R.string.capture_too_soon, R.string.capture_finish_anyway) { recording?.stop() }
            else -> recording?.stop()
        }
    }

    /** Asks without stopping the recording, so that going on costs nothing. */
    private fun ask(question: Int, other: Int, then: () -> Unit) {
        views.question.text = words.getString(question)
        views.other.text = words.getString(other)
        views.other.setOnClickListener {
            views.panel.isVisible = false
            then()
        }
        views.panel.isVisible = true
    }

    private fun start() {
        val video = video ?: return
        if (recordings.room < ROOM) {
            trouble = R.string.capture_no_room
            return show()
        }
        val part = recordings.fresh()
        val output = FileOutputOptions.Builder(part).setDurationLimitMillis(LONGEST).build()
        started = SystemClock.elapsedRealtime()
        wanted = true
        guide = Guide(started)
        recording = video.output.prepareRecording(this, output).start(screen) { event ->
            if (event is VideoRecordEvent.Finalize) end(part, event)
        }
        show()
    }

    /** It also gets here on its own: when it reaches the limit, when the phone fills up or when a call comes in. */
    private fun end(part: File, event: VideoRecordEvent.Finalize) {
        val long = event.recordingStats.recordedDurationNanos / 1_000_000
        if (event.hasError()) Log.w(TAG, "The recording ended with error ${event.error}", event.cause)
        val doubt = guide?.doubt(SystemClock.elapsedRealtime())
        recording = null
        guide = null
        if (wanted && long >= SHORTEST && recordings.keep(part, doubt) != null) {
            setResult(RESULT_OK)
            finish()
        } else {
            part.delete()
            hold(false)
            show()
        }
    }

    private fun show() {
        val guide = guide
        val now = SystemClock.elapsedRealtime()
        views.button.isActivated = guide != null
        views.button.isEnabled = video != null
        views.button.contentDescription = words.getString(if (guide == null) R.string.capture_record else R.string.capture_stop)
        views.leave.isVisible = guide == null
        views.how.isVisible = guide == null && trouble == null
        views.clock.isVisible = guide != null
        views.lap.isVisible = guide != null && guide.lap < 3
        views.ring.show(guide?.let { it.rings[min(it.lap, 2)] }, aim.yaw)
        if (guide == null) {
            said = null
            views.how.text = words.getString(R.string.capture_ready_how)
            return write(trouble ?: if (gloomy) R.string.capture_dark else R.string.capture_ready)
        }
        val seconds = (now - started) / 1000
        views.clock.text = String.format(Locale.ROOT, "%d:%02d", seconds / 60, seconds % 60)
        views.lap.text = words.getString(R.string.capture_lap, min(guide.lap, 2) + 1)
        val says = guide.says
        if (says != said) feel(says)
        if (says != said || seconds != noted) {
            Log.d(TAG, "At $seconds s: $says, with brightness ${look.brightness}, detail ${look.detail}, ISO $iso and pitch ${aim.pitch}")
        }
        said = says
        noted = seconds
        write(if (now - started > LONGEST - 30_000 && says >= Say.LEFT) R.string.capture_ending else TEXTS.getValue(says))
    }

    /** A screen reader repeats a text each time it is set, even if it is the same one. */
    private fun write(text: Int) {
        val hint = words.getString(text)
        if (views.hint.text.toString() != hint) views.hint.text = hint
    }

    /** The person looks at the place more than at the screen: they also feel it in their hand. */
    private fun feel(says: Say) {
        val touch = when {
            says < Say.LEFT -> HapticFeedbackConstants.LONG_PRESS
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.R -> HapticFeedbackConstants.CONFIRM
            else -> HapticFeedbackConstants.VIRTUAL_KEY
        }
        (views.root as View).performHapticFeedback(touch)
    }

    companion object {
        const val LANGUAGE = "language"
        private const val TAG = "DentroCapture"
        /** The service takes between 10 seconds and 5 minutes. */
        private const val SHORTEST = 10_500L
        private const val LONGEST = 285_000L
        private const val ROOM = 1_000_000_000L

        private var configured = false

        /** It opens sooner when it does not get every other camera ready, and it does not matter if one of them is broken. */
        @OptIn(ExperimentalCameraProviderConfiguration::class)
        private fun onlyTheBackOne() {
            if (configured) return // CameraX takes it once, before it starts
            val config = CameraXConfig.Builder.fromConfig(Camera2Config.defaultConfig())
            ProcessCameraProvider.configureInstance(config.setAvailableCamerasLimiter(CameraSelector.DEFAULT_BACK_CAMERA).build())
            configured = true
        }

        private val TEXTS = mapOf(
            Say.DARK to R.string.capture_dark, Say.SLOWER to R.string.capture_slower, Say.UPRIGHT to R.string.capture_upright, Say.BARE to R.string.capture_bare,
            Say.RAISE to R.string.capture_raise, Say.LOWER to R.string.capture_lower, Say.LEFT to R.string.capture_left, Say.RIGHT to R.string.capture_right,
            Say.AHEAD to R.string.capture_ahead, Say.DOWN to R.string.capture_down, Say.UP to R.string.capture_up, Say.DONE to R.string.capture_done,
        )
    }
}
