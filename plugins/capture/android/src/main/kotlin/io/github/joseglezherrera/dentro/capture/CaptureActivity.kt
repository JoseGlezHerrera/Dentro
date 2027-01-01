package io.github.joseglezherrera.dentro.capture

import android.content.res.Configuration
import android.content.res.Resources
import android.graphics.Color
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.util.Log
import android.view.HapticFeedbackConstants
import android.view.View
import android.view.WindowManager
import androidx.activity.SystemBarStyle
import androidx.activity.addCallback
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.isVisible
import androidx.core.view.updatePadding
import io.github.joseglezherrera.dentro.capture.databinding.CaptureBinding
import java.io.File
import java.util.Locale
import java.util.concurrent.Executors
import kotlin.math.min
import kotlin.math.sqrt

/** The camera, saying one thing at a time. It ends with a whole video in [Recordings], or with nothing. */
class CaptureActivity : AppCompatActivity(), SensorEventListener {
    private val views by lazy { CaptureBinding.inflate(layoutInflater) }
    private val recordings by lazy { Recordings(filesDir) }
    private val sensors by lazy { getSystemService(SensorManager::class.java) }
    private val eyes = Executors.newSingleThreadExecutor()
    private val exposure = Exposure()

    private lateinit var lens: Lens
    private var ready = false
    private var recording = false
    private var guide: Guide? = null
    private var started = 0L
    private var wanted = true
    private var trouble: Int? = R.string.capture_opening

    private var aim = Aim(0f, 0f, 0f)
    private var look = Look(0f, 0f)
    private var gloomy = false
    private var light = Light(null, null)
    private var said: Say? = null
    private var noted = -1L

    /** What is recorded of the place, if the camera knows where it is. Each recording starts its own. */
    @Volatile private var covered: Covered? = null
    /** From where the sensors say it points to where the camera says: they do not agree on which way is ahead. */
    private var drift = 0f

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
        views.legend.text = words.getString(R.string.capture_legend)
        views.leave.text = words.getString(R.string.capture_leave)
        views.leave.setOnClickListener { finish() }
        views.goOn.text = words.getString(R.string.capture_go_on)
        views.goOn.setOnClickListener { views.panel.isVisible = false }
        views.button.setOnClickListener { press() }
        onBackPressedDispatcher.addCallback(this) { if (!recording) finish() else press() }
        lens = if (!Trace.plain(filesDir) && PlacedLens.possible(this)) PlacedLens(this, views.placed, eyes, sight) else plain()
        show()
    }

    private fun plain(): Lens {
        views.placed.isVisible = false
        views.preview.isVisible = true
        return PlainLens(this, views.preview, eyes, sight)
    }

    override fun onResume() {
        super.onResume()
        val rotation = sensors.getDefaultSensor(Sensor.TYPE_GAME_ROTATION_VECTOR) ?: sensors.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR)
        for (sensor in listOfNotNull(rotation, sensors.getDefaultSensor(Sensor.TYPE_GYROSCOPE))) {
            sensors.registerListener(this, sensor, SensorManager.SENSOR_DELAY_GAME)
        }
        lens.open()
    }

    override fun onPause() {
        super.onPause()
        sensors.unregisterListener(this)
        lens.close()
    }

    override fun onDestroy() {
        super.onDestroy()
        eyes.shutdown()
    }

    private val sight = object : Sight {
        override fun ready() {
            ready = true
            trouble = null
            show()
        }

        /** If it is the one that knows where it is, there is still the other one. */
        override fun broken(error: Exception) {
            Log.e(TAG, "The camera could not be opened", error)
            ready = false
            if (lens is PlacedLens && !isDestroyed) {
                lens = plain().also { it.open() }
            } else {
                trouble = R.string.capture_no_camera
            }
            show()
        }

        override fun sees(at: Long, look: Look, light: Light, settled: Boolean) {
            this@CaptureActivity.look = look
            this@CaptureActivity.light = light
            gloomy = gloomy(look.brightness, light.iso)
            guide?.sees(at, look, light)
            if (guide != null && lens.holds && exposure.sees(at, look.brightness, settled && !gloomy)) hold(exposure.locked)
            show()
        }

        override fun stands(at: Long, here: Spot, aim: Aim, points: FloatArray) {
            val covered = covered ?: return
            covered.look(here, points)
            val (plan, missing) = covered.plan() to covered.missing(here)
            Trace.add(here, aim, points)
            val part = next(missing, here, aim, goal)
            goal = part?.middle
            val left = part?.let {
                val (turn, up) = towards(here, aim, part.middle)
                Left(turn, up - aim.pitch, part.away, part.once)
            }
            val done = covered.done
            runOnUiThread { if (covered === this@CaptureActivity.covered) knows(at, here, aim, plan, missing, left, done) }
        }

        /** It also gets here on its own: when it reaches the limit, when the phone fills up or when a call comes in. */
        override fun ended(part: File, millis: Long) {
            val doubt = guide?.doubt(SystemClock.elapsedRealtime())
            recording = false
            guide = null
            covered = null
            if (wanted && millis >= SHORTEST && recordings.keep(part, doubt) != null) {
                setResult(RESULT_OK)
                finish()
            } else {
                part.delete()
                hold(false)
                show()
            }
        }
    }

    private fun knows(at: Long, here: Spot, aim: Aim, plan: Map<Pair<Int, Int>, Known>, missing: List<Missing>, left: Left?, done: Int) {
        drift = turn(this.aim.yaw, aim.yaw)
        guide?.stands(at, left, done)
        views.map.show(plan, here)
        if (at / 1000 == mapped) return
        mapped = at / 1000
        Log.d(TAG, "It has $done cubes and ${plan.values.count { it == Known.DONE }} of ${plan.size} squares. Missing: ${missing.take(3).map { it.cells }}, $left")
    }

    private var mapped = 0L
    /** Where they are being sent. */
    private var goal: Spot? = null

    /** The colour of the light is settled once, at the beginning. The exposure can move again if it has to. */
    private fun hold(locked: Boolean) {
        Log.d(TAG, "The exposure ${if (locked) "stays as it is" else "can move"}, with brightness ${look.brightness} and $light")
        lens.hold(locked)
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
                lens.stop()
            }
            guide.tooSoon(now) -> ask(R.string.capture_too_soon, R.string.capture_finish_anyway) { lens.stop() }
            else -> lens.stop()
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
        if (!ready) return
        if (recordings.room < ROOM) {
            trouble = R.string.capture_no_room
            return show()
        }
        started = SystemClock.elapsedRealtime()
        wanted = true
        guide = Guide(started)
        covered = if (lens is PlacedLens) Covered() else null
        Trace.start(filesDir)
        recording = true
        lens.record(recordings.fresh())
        show()
    }

    private fun show() {
        val guide = guide
        val now = SystemClock.elapsedRealtime()
        views.button.isActivated = guide != null
        views.button.isEnabled = ready
        views.button.contentDescription = words.getString(if (guide == null) R.string.capture_record else R.string.capture_stop)
        views.leave.isVisible = guide == null
        views.how.isVisible = guide == null && trouble == null
        views.clock.isVisible = guide != null
        views.lap.isVisible = guide != null && guide.lap < 3
        views.around.isVisible = covered != null
        views.map.turn(aim.yaw + drift)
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
            Log.d(TAG, "At $seconds s: $says, with brightness ${look.brightness}, detail ${look.detail}, $light and pitch ${aim.pitch}")
        }
        said = says
        noted = seconds
        write(if (now - started > Lens.LONGEST - 30_000 && says >= Say.LEFT) R.string.capture_ending else TEXTS.getValue(says))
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
        /** The service takes 10 seconds or more. */
        private const val SHORTEST = 10_500L
        private const val ROOM = 1_000_000_000L

        private val TEXTS = mapOf(
            Say.DARK to R.string.capture_dark, Say.SLOWER to R.string.capture_slower, Say.UPRIGHT to R.string.capture_upright, Say.BARE to R.string.capture_bare,
            Say.RAISE to R.string.capture_raise, Say.LOWER to R.string.capture_lower, Say.LEFT to R.string.capture_left, Say.RIGHT to R.string.capture_right,
            Say.CLOSER to R.string.capture_closer, Say.ASIDE to R.string.capture_aside,
            Say.AHEAD to R.string.capture_ahead, Say.DOWN to R.string.capture_down, Say.UP to R.string.capture_up, Say.DONE to R.string.capture_done,
        )
    }
}
