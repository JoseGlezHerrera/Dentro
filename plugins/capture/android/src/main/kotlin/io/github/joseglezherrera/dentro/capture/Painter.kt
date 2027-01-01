package io.github.joseglezherrera.dentro.capture

import android.opengl.EGL14
import android.opengl.EGLConfig
import android.opengl.EGLContext
import android.opengl.EGLDisplay
import android.opengl.EGLExt
import android.opengl.EGLSurface
import android.opengl.GLES11Ext
import android.opengl.GLES20
import android.view.Surface
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer

/** Draws the camera's picture, [texture], on the screen and on the video. Everything on the thread that made it. */
internal class Painter(screen: Surface) {
    private val display: EGLDisplay = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY)
    private val config: EGLConfig
    private val context: EGLContext
    private val window: EGLSurface
    private val program: Int
    val texture: Int

    /** The corners of a picture, and where each of them is in the texture. */
    val corners: FloatBuffer = floats(-1f, -1f, 1f, -1f, -1f, 1f, 1f, 1f)
    val places: FloatBuffer = floats(0f, 0f, 0f, 0f, 0f, 0f, 0f, 0f)

    init {
        EGL14.eglInitialize(display, IntArray(1), 0, IntArray(1), 0)
        val asked = intArrayOf(
            EGL14.EGL_RED_SIZE, 8, EGL14.EGL_GREEN_SIZE, 8, EGL14.EGL_BLUE_SIZE, 8,
            EGL14.EGL_RENDERABLE_TYPE, EGL14.EGL_OPENGL_ES2_BIT, EGLExt.EGL_RECORDABLE_ANDROID, 1, EGL14.EGL_NONE,
        )
        val found = arrayOfNulls<EGLConfig>(1)
        EGL14.eglChooseConfig(display, asked, 0, found, 0, 1, IntArray(1), 0)
        config = checkNotNull(found[0]) { "the graphics chip cannot draw on a video" }
        context = EGL14.eglCreateContext(display, config, EGL14.EGL_NO_CONTEXT, intArrayOf(EGL14.EGL_CONTEXT_CLIENT_VERSION, 2, EGL14.EGL_NONE), 0)
        window = on(screen)
        EGL14.eglMakeCurrent(display, window, window, context)
        EGL14.eglSwapInterval(display, 0) // the video does not wait for the screen
        texture = IntArray(1).also { GLES20.glGenTextures(1, it, 0) }[0]
        GLES20.glBindTexture(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, texture)
        for (filter in listOf(GLES20.GL_TEXTURE_MIN_FILTER, GLES20.GL_TEXTURE_MAG_FILTER)) {
            GLES20.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, filter, GLES20.GL_LINEAR)
        }
        for (side in listOf(GLES20.GL_TEXTURE_WRAP_S, GLES20.GL_TEXTURE_WRAP_T)) {
            GLES20.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, side, GLES20.GL_CLAMP_TO_EDGE)
        }
        program = GLES20.glCreateProgram()
        for ((kind, code) in listOf(GLES20.GL_VERTEX_SHADER to VERTEX, GLES20.GL_FRAGMENT_SHADER to FRAGMENT)) {
            val shader = GLES20.glCreateShader(kind)
            GLES20.glShaderSource(shader, code)
            GLES20.glCompileShader(shader)
            GLES20.glAttachShader(program, shader)
        }
        GLES20.glLinkProgram(program)
        val linked = IntArray(1).also { GLES20.glGetProgramiv(program, GLES20.GL_LINK_STATUS, it, 0) }[0]
        check(linked == GLES20.GL_TRUE) { "the picture cannot be drawn: ${GLES20.glGetProgramInfoLog(program)}" }
    }

    fun on(surface: Surface): EGLSurface {
        val made = EGL14.eglCreateWindowSurface(display, config, surface, intArrayOf(EGL14.EGL_NONE), 0)
        check(made != EGL14.EGL_NO_SURFACE) { "it cannot draw there" }
        return made
    }

    /** Fills a screen of [width] x [height] with the picture, which is 9:16, leaving out what does not fit. */
    fun show(width: Int, height: Int) {
        val wide = maxOf(width, height * 9 / 16)
        val tall = maxOf(height, width * 16 / 9)
        draw(window, (width - wide) / 2, (height - tall) / 2, wide, tall)
        EGL14.eglSwapBuffers(display, window)
    }

    /** Puts the picture in the video, [nanos] after its beginning. */
    fun write(video: EGLSurface, nanos: Long) {
        draw(video, 0, 0, 1080, 1920)
        EGLExt.eglPresentationTimeANDROID(display, video, nanos)
        EGL14.eglSwapBuffers(display, video)
    }

    private fun draw(on: EGLSurface, x: Int, y: Int, width: Int, height: Int) {
        EGL14.eglMakeCurrent(display, on, on, context)
        GLES20.glViewport(x, y, width, height)
        GLES20.glUseProgram(program)
        GLES20.glBindTexture(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, texture)
        for ((name, values) in listOf("corner" to corners, "place" to places)) {
            val at = GLES20.glGetAttribLocation(program, name)
            GLES20.glEnableVertexAttribArray(at)
            GLES20.glVertexAttribPointer(at, 2, GLES20.GL_FLOAT, false, 0, values)
        }
        GLES20.glDrawArrays(GLES20.GL_TRIANGLE_STRIP, 0, 4)
    }

    fun drop(surface: EGLSurface) {
        EGL14.eglMakeCurrent(display, window, window, context)
        EGL14.eglDestroySurface(display, surface)
    }

    fun close() {
        EGL14.eglMakeCurrent(display, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT)
        EGL14.eglDestroySurface(display, window)
        EGL14.eglDestroyContext(display, context)
        EGL14.eglReleaseThread()
    }

    private companion object {
        const val VERTEX = "attribute vec4 corner; attribute vec2 place; varying vec2 at; void main() { gl_Position = corner; at = place; }"
        // With less precision than this, a picture of 1920 points is off by up to one of them.
        const val FRAGMENT = "#extension GL_OES_EGL_image_external : require\nprecision highp float; varying vec2 at; " +
            "uniform samplerExternalOES picture; void main() { gl_FragColor = texture2D(picture, at); }"

        fun floats(vararg values: Float): FloatBuffer =
            ByteBuffer.allocateDirect(values.size * 4).order(ByteOrder.nativeOrder()).asFloatBuffer().apply { put(values).rewind() }
    }
}
