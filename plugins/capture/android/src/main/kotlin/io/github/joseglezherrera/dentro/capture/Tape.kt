package io.github.joseglezherrera.dentro.capture

import android.media.MediaCodec
import android.media.MediaFormat
import android.media.MediaMuxer
import android.os.Handler
import android.os.HandlerThread
import android.util.Log
import android.view.Surface
import java.io.File

/** A video being written in [part]: what is drawn on [surface] goes in. When it is whole, it tells how long it is. */
internal class Tape(private val part: File, chip: String, format: MediaFormat, private val ended: (Long) -> Unit) {
    private val thread = HandlerThread("tape").apply { start() }
    private val encoder = MediaCodec.createByCodecName(chip)
    private val muxer = MediaMuxer(part.path, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
    private var track = -1
    private var last = 0L
    private var over = false
    val surface: Surface

    init {
        encoder.setCallback(object : MediaCodec.Callback() {
            override fun onInputBufferAvailable(codec: MediaCodec, index: Int) = Unit

            override fun onOutputFormatChanged(codec: MediaCodec, format: MediaFormat) = careful {
                track = muxer.addTrack(format)
                muxer.start()
            }

            override fun onOutputBufferAvailable(codec: MediaCodec, index: Int, info: MediaCodec.BufferInfo) = careful {
                if (info.size > 0 && info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG == 0) {
                    muxer.writeSampleData(track, codec.getOutputBuffer(index)!!, info)
                    last = info.presentationTimeUs
                }
                codec.releaseOutputBuffer(index, false)
                if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) close()
            }

            override fun onError(codec: MediaCodec, error: MediaCodec.CodecException) {
                Log.w(TAG, "The video could not go on", error)
                close()
            }
        }, Handler(thread.looper))
        encoder.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
        surface = encoder.createInputSurface()
        encoder.start()
    }

    /** Nothing else is coming. What is still being written gets to the end. */
    fun finish() = encoder.signalEndOfInputStream()

    /** The phone can fill up at any moment: what was written until then may still be good. */
    private fun careful(work: () -> Unit) {
        if (over) return
        try {
            work()
        } catch (error: RuntimeException) {
            Log.w(TAG, "The video could not go on", error)
            close()
        }
    }

    private fun close() {
        if (over) return
        over = true
        for (step in listOf(encoder::stop, encoder::release, muxer::stop, muxer::release, surface::release)) {
            try {
                step()
            } catch (error: RuntimeException) {
                Log.w(TAG, "The video did not close well", error)
            }
        }
        ended(last / 1000)
        thread.quitSafely()
    }

    private companion object {
        const val TAG = "DentroCapture"
    }
}
