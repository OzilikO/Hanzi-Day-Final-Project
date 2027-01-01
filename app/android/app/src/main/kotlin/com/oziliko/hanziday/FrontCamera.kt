package com.oziliko.hanziday

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.SystemClock
import android.util.Log
import android.util.Size
import android.view.WindowManager
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.core.content.ContextCompat
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.framework.image.MPImage
import com.google.mediapipe.tasks.core.BaseOptions
import io.flutter.embedding.android.FlutterActivity
import io.flutter.plugin.common.EventChannel
import java.io.File
import java.nio.ByteBuffer
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/** A MediaPipe model that finds something in the pictures, one after the other. */
interface Finder : AutoCloseable {
    /** What the app gets to know about a picture. [time]: milliseconds. */
    fun find(
        picture: MPImage,
        time: Long,
    ): Map<String, Any>
}

/**
 * Runs a [Finder] on the pictures of the front camera and sends what it finds to
 * the app. Only numbers go to the app; the pictures are thrown away at once.
 */
class FrontCamera(
    private val activity: FlutterActivity,
    private val permission: Int, // the number of the question for the camera
    private val load: (Context, BaseOptions) -> Finder,
) : EventChannel.StreamHandler {
    private var sink: EventChannel.EventSink? = null // used only on the main thread
    private var model = ""
    private var worker: ExecutorService? = null
    private var analyzer: Analyzer? = null
    private var stopCamera: (() -> Unit)? = null

    override fun onListen(
        arguments: Any?,
        events: EventChannel.EventSink,
    ) {
        stop()
        sink = events
        model = arguments as String
        if (activity.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            start()
        } else {
            activity.requestPermissions(arrayOf(Manifest.permission.CAMERA), permission)
        }
    }

    override fun onCancel(arguments: Any?) {
        sink = null
        stop()
    }

    /** The answer to "May HanziDay use the camera?" */
    fun onPermission(
        code: Int,
        granted: Boolean,
    ) {
        if (code != permission || sink == null) return
        if (granted) start() else sink?.error("camera_denied", "The camera is not allowed.", null)
    }

    private fun start() {
        activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val thread = Executors.newSingleThreadExecutor()
        worker = thread
        val analyzer = Analyzer(thread)
        this.analyzer = analyzer
        val waiting = ProcessCameraProvider.getInstance(activity)
        waiting.addListener({
            if (worker !== thread) return@addListener // stopped in the meantime
            try {
                val provider = waiting.get()
                val pictures =
                    ImageAnalysis
                        .Builder()
                        .setResolutionSelector(
                            ResolutionSelector
                                .Builder()
                                .setResolutionStrategy(
                                    ResolutionStrategy(
                                        Size(640, 480),
                                        ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER,
                                    ),
                                ).build(),
                        ).setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888)
                        .setOutputImageRotationEnabled(true)
                        .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                        .build()
                pictures.setAnalyzer(thread, analyzer)
                provider.unbindAll()
                provider.bindToLifecycle(activity, CameraSelector.DEFAULT_FRONT_CAMERA, pictures)
                stopCamera = {
                    pictures.clearAnalyzer()
                    provider.unbind(pictures)
                }
            } catch (error: Exception) {
                fail(error)
            }
        }, ContextCompat.getMainExecutor(activity))
    }

    fun stop() {
        if (worker == null) return
        activity.window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        stopCamera?.invoke()
        stopCamera = null
        analyzer?.let { worker?.execute(it::close) }
        analyzer = null
        worker?.shutdown() // after what is still waiting
        worker = null
    }

    private fun fail(error: Throwable) {
        Log.e(TAG, "Front camera", error)
        activity.runOnUiThread { sink?.error("camera", error.toString(), null) }
    }

    /** The model belongs to one thread: made, used and closed there. */
    private inner class Analyzer(
        private val thread: ExecutorService,
    ) : ImageAnalysis.Analyzer {
        private var finder: Finder? = null
        private var done = false
        private var pictures = 0
        private var busy = 0L
        private var ages = 0L

        override fun analyze(image: ImageProxy) {
            if (done) return image.close()
            try {
                val time = SystemClock.uptimeMillis()
                val age = age(image.imageInfo.timestamp)
                val taken = System.currentTimeMillis() - age
                val bitmap = image.use { it.toBitmap() }
                val finder = this.finder ?: open().also { this.finder = it }
                val found = finder.find(BitmapImageBuilder(bitmap).build(), time) + mapOf("t" to time, "taken" to taken)
                activity.runOnUiThread { if (worker === thread) sink?.success(found) }
                ages += age
                busy += SystemClock.uptimeMillis() - time
                if (++pictures % 100 == 0) {
                    Log.i(TAG, "${bitmap.width} x ${bitmap.height}, ${busy / 100} ms per picture, ${ages / 100} ms old")
                    busy = 0
                    ages = 0
                }
            } catch (error: Throwable) {
                done = true
                fail(error)
            }
        }

        fun close() {
            done = true
            finder?.close()
            finder = null
        }

        private fun open(): Finder {
            val bytes = File(model).readBytes()
            val buffer = ByteBuffer.allocateDirect(bytes.size).put(bytes).apply { rewind() }
            return load(activity, BaseOptions.builder().setModelAssetBuffer(buffer).build())
        }

        /** Milliseconds since the picture was taken. Phones use one of two clocks. */
        private fun age(timestamp: Long): Long =
            listOf(SystemClock.elapsedRealtimeNanos(), System.nanoTime())
                .map { (it - timestamp) / 1_000_000 }
                .firstOrNull { it in 0..1000 } ?: 0
    }

    private companion object {
        const val TAG = "HanziDay"
    }
}
