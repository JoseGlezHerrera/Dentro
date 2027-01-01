package io.github.joseglezherrera.dentro.capture

import android.app.Activity
import android.media.Image
import android.opengl.EGLSurface
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import android.util.Log
import android.view.Surface
import android.view.SurfaceHolder
import android.view.SurfaceView
import androidx.core.content.ContextCompat
import com.google.ar.core.ArCoreApk
import com.google.ar.core.CameraConfig
import com.google.ar.core.CameraConfigFilter
import com.google.ar.core.Config
import com.google.ar.core.Coordinates2d
import com.google.ar.core.Frame
import com.google.ar.core.ImageMetadata
import com.google.ar.core.Session
import com.google.ar.core.TrackingState
import com.google.ar.core.exceptions.MetadataNotFoundException
import com.google.ar.core.exceptions.NotYetAvailableException
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executor
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/**
 * The camera in the hands of ARCore, which tells where the phone is and how far things are. None of that is kept or
 * leaves the phone. The video is ours, drawn from the same picture that it looks at.
 *
 * Everything that touches the camera or draws happens in one thread, [gl]. [eyes] is where pictures are looked at.
 */
internal class PlacedLens(
    private val activity: Activity,
    private val view: SurfaceView,
    private val eyes: Executor,
    private val sight: Sight,
) : Lens, SurfaceHolder.Callback {
    private val gl = Handler(HandlerThread("lens").apply { start() }.looper)
    private val screen = ContextCompat.getMainExecutor(activity)

    // Of the main thread
    private var wanted = false
    private var running = false
    private var surface: Surface? = null
    private var size = 0 to 0

    // Of the thread that draws
    private var awake = false
    private var painter: Painter? = null
    private var session: Session? = null
    private var tape: Tape? = null
    private var film: EGLSurface? = null
    private var began = 0L
    private var last = 0L
    private var looked = 0L
    private var measured = 0L
    private var depthOf = 0L
    private val looking = AtomicBoolean()
    private val measuring = AtomicBoolean()

    init {
        view.holder.addCallback(this)
    }

    override fun open() {
        wanted = true
        begin()
    }

    override fun close() {
        wanted = false
        end()
    }

    override fun surfaceCreated(holder: SurfaceHolder) = Unit

    override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) {
        surface = holder.surface
        size = width to height
        begin()
    }

    override fun surfaceDestroyed(holder: SurfaceHolder) {
        surface = null
        end()
    }

    private fun begin() {
        val surface = surface ?: return
        if (!wanted || running) return
        running = true
        gl.post { careful { start(surface) } }
    }

    /** Waits until nothing else will be drawn: the screen is about to go. */
    private fun end() {
        if (!running) return
        running = false
        val quiet = CountDownLatch(1)
        gl.post { shut(quiet) }
        quiet.await(3, TimeUnit.SECONDS)
    }

    private fun careful(work: () -> Unit) {
        try {
            work()
        } catch (error: Exception) {
            fail(error)
        }
    }

    private fun fail(error: Exception) {
        if (!awake) return // it was being closed
        shut(CountDownLatch(1))
        screen.execute {
            running = false
            sight.broken(error)
        }
    }

    private fun shut(quiet: CountDownLatch) {
        val session = session
        val steps = listOf<() -> Unit>(
            ::cut, { session?.pause() }, { painter?.close() }, { quiet.countDown() }, { session?.close() },
        )
        this.session = null
        awake = false
        for (step in steps) {
            try {
                step()
            } catch (error: Exception) {
                Log.w(TAG, "The camera did not close well", error)
            }
        }
        painter = null
        last = 0
    }

    private fun start(surface: Surface) {
        awake = true
        val painter = Painter(surface).also { this.painter = it }
        val session = Session(activity).also { this.session = it }
        val back = CameraConfigFilter(session).setFacingDirection(CameraConfig.FacingDirection.BACK)
        // The smallest pictures for looking at: what matters is the other one, the one that is drawn and recorded.
        session.cameraConfig = session.getSupportedCameraConfigs(back)
            .filter { it.fpsRange.upper == 30 && it.textureSize.width == 1920 && it.textureSize.height == 1080 }
            .minByOrNull { it.imageSize.width } ?: throw IllegalStateException("the camera does not give 1080p")
        session.configure(Config(session).apply {
            updateMode = Config.UpdateMode.BLOCKING // each turn waits for a new picture
            focusMode = Config.FocusMode.AUTO
            planeFindingMode = Config.PlaneFindingMode.DISABLED
            lightEstimationMode = Config.LightEstimationMode.DISABLED
            if (session.isDepthModeSupported(Config.DepthMode.RAW_DEPTH_ONLY)) depthMode = Config.DepthMode.RAW_DEPTH_ONLY
        })
        session.setCameraTextureName(painter.texture)
        session.setDisplayGeometry(Surface.ROTATION_0, 1080, 1920)
        session.resume()
        turn(session)
    }

    private fun turn(session: Session) {
        if (this.session != session) return
        careful {
            frame(session)
            gl.post { turn(session) }
        }
    }

    /** ARCore forbids changing the camera's settings while it works: it loses its way. The solver evens out the light later. */
    override val holds = false

    override fun hold(locked: Boolean) = Unit

    override fun record(part: File) {
        gl.post {
            try {
                val (chip, format) = checkNotNull(upright())
                val tape = Tape(part, chip, format) { millis -> screen.execute { sight.ended(part, millis) } }
                this.tape = tape
                film = painter!!.on(tape.surface)
                began = 0
            } catch (error: Exception) {
                Log.e(TAG, "It could not start to record", error)
                if (tape == null) screen.execute { sight.ended(part, 0) } else cut()
            }
        }
    }

    override fun stop() {
        gl.post(::cut)
    }

    private fun cut() {
        film?.let { painter?.drop(it) }
        tape?.finish()
        film = null
        tape = null
    }

    private fun frame(session: Session) {
        val painter = painter ?: return
        val frame = session.update()
        if (frame.timestamp == 0L || frame.timestamp == last) return
        if (last == 0L) {
            frame.transformCoordinates2d(
                Coordinates2d.OPENGL_NORMALIZED_DEVICE_COORDINATES, painter.corners, Coordinates2d.TEXTURE_NORMALIZED, painter.places,
            )
            painter.corners.rewind()
            painter.places.rewind()
            Log.d(TAG, "It records at ${session.cameraConfig.textureSize}, looks at ${session.cameraConfig.imageSize} and knows where it is")
            screen.execute(sight::ready)
        }
        last = frame.timestamp
        film?.let {
            if (began == 0L) began = frame.timestamp
            painter.write(it, frame.timestamp - began)
            if (frame.timestamp - began > Lens.LONGEST * 1_000_000) cut()
        }
        painter.show(size.first, size.second)
        val now = SystemClock.elapsedRealtime()
        if (now - looked >= 100 && !looking.get()) look(now, frame)
        if (now - measured >= 250 && !measuring.get()) measure(now, frame)
    }

    private fun look(now: Long, frame: Frame) {
        val image = availableOrNull(frame::acquireCameraImage) ?: return
        looked = now
        val (width, height, stride) = Triple(image.width, image.height, image.planes[0].rowStride)
        val luma = image.use { copy(it) }
        val light = light(frame)
        looking.set(true)
        eyes.execute {
            val look = look(luma, stride, width, height)
            looking.set(false)
            screen.execute { sight.sees(now, look, light, true) }
        }
    }

    private fun measure(now: Long, frame: Frame) {
        val camera = frame.camera
        if (camera.trackingState != TrackingState.TRACKING) return
        measured = now
        val pose = camera.pose
        val here = Spot(pose.tx(), pose.ty(), pose.tz())
        val back = pose.zAxis
        val matrix = FloatArray(16).also { pose.toMatrix(it, 0) }
        val lens = camera.textureIntrinsics
        val (focal, centre, whole) = Triple(lens.focalLength, lens.principalPoint, lens.imageDimensions)
        val depth = availableOrNull(frame::acquireRawDepthImage16Bits)?.use { if (it.timestamp == depthOf) null else shotOf(it, frame) }
        measuring.set(true)
        eyes.execute {
            val points = depth?.spread(focal[0] / whole[0], focal[1] / whole[1], centre[0] / whole[0], centre[1] / whole[1], matrix)
            sight.stands(now, here, aimOf(-back[0], -back[1], -back[2]), points ?: FloatArray(0))
            measuring.set(false)
        }
    }

    private fun shotOf(image: Image, frame: Frame): Shot? {
        depthOf = image.timestamp
        val trust = availableOrNull(frame::acquireRawDepthConfidenceImage)?.use { copy(it) to it.planes[0].rowStride } ?: return null
        return Shot(copy(image).order(ByteOrder.LITTLE_ENDIAN), image.planes[0].rowStride, trust.first, trust.second, image.width, image.height)
    }

    private fun copy(image: Image): ByteBuffer {
        val from = image.planes[0].buffer
        return ByteBuffer.allocate(from.remaining()).apply { put(from).rewind() }
    }

    private fun light(frame: Frame): Light = try {
        val told = frame.imageMetadata
        Light(told.getInt(ImageMetadata.SENSOR_SENSITIVITY), told.getLong(ImageMetadata.SENSOR_EXPOSURE_TIME) / 1_000_000f)
    } catch (_: NotYetAvailableException) {
        Light(null, null)
    } catch (_: MetadataNotFoundException) {
        Light(null, null)
    }

    private fun availableOrNull(acquire: () -> Image): Image? = try {
        acquire()
    } catch (_: NotYetAvailableException) {
        null
    }

    companion object {
        private const val TAG = "DentroCapture"

        /** It is there already, and this phone can record with it. Nobody is asked to install anything. */
        fun possible(activity: Activity): Boolean =
            ArCoreApk.getInstance().checkAvailability(activity) == ArCoreApk.Availability.SUPPORTED_INSTALLED && upright() != null
    }
}
