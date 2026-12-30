package com.oziliko.hanziday

import android.Manifest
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
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.gesturerecognizer.GestureRecognizer
import com.google.mediapipe.tasks.vision.gesturerecognizer.GestureRecognizerResult
import io.flutter.embedding.android.FlutterActivity
import io.flutter.plugin.common.EventChannel
import java.io.File
import java.nio.ByteBuffer
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/**
 * Finds up to two hands in the pictures of the front camera with MediaPipe, for
 * lib/services/hands.dart. Only the points of the hands go to the app; the
 * pictures are thrown away at once.
 */
class HandCamera(
    private val activity: FlutterActivity,
) : EventChannel.StreamHandler {
    private var sink: EventChannel.EventSink? = null // used only on the main thread
    private var model = ""
    private var worker: ExecutorService? = null
    private var finder: Finder? = null
    private var stopCamera: (() -> Unit)? = null

    override fun onListen(arguments: Any?, events: EventChannel.EventSink) {
        stop()
        sink = events
        model = arguments as String
        if (activity.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            start()
        } else {
            activity.requestPermissions(arrayOf(Manifest.permission.CAMERA), PERMISSION)
        }
    }

    override fun onCancel(arguments: Any?) {
        sink = null
        stop()
    }

    /** The answer to "May HanziDay use the camera?" */
    fun onPermission(granted: Boolean) {
        if (sink == null) return
        if (granted) start() else sink?.error("camera_denied", "The camera is not allowed.", null)
    }

    private fun start() {
        activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val thread = Executors.newSingleThreadExecutor()
        worker = thread
        val finder = Finder(thread)
        this.finder = finder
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
                pictures.setAnalyzer(thread, finder)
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
        activity.window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        stopCamera?.invoke()
        stopCamera = null
        finder?.let { worker?.execute(it::close) }
        finder = null
        worker?.shutdown() // after what is still waiting
        worker = null
    }

    private fun fail(error: Throwable) {
        Log.e(TAG, "Hand camera", error)
        activity.runOnUiThread { sink?.error("hands", error.toString(), null) }
    }

    /** The model belongs to one thread: made, used and closed there. */
    private inner class Finder(
        private val thread: ExecutorService,
    ) : ImageAnalysis.Analyzer {
        private var recognizer: GestureRecognizer? = null
        private var done = false
        private var pictures = 0
        private var busy = 0L

        override fun analyze(image: ImageProxy) {
            if (done) return image.close()
            try {
                val time = SystemClock.uptimeMillis()
                val bitmap = image.use { it.toBitmap() }
                val found = (recognizer ?: load().also { recognizer = it })
                    .recognizeForVideo(BitmapImageBuilder(bitmap).build(), time)
                report(found, time)
                busy += SystemClock.uptimeMillis() - time
                if (++pictures % 100 == 0) {
                    Log.i(TAG, "${bitmap.width} x ${bitmap.height}, ${busy / 100} ms per picture")
                    busy = 0
                }
            } catch (error: Throwable) {
                done = true
                fail(error)
            }
        }

        fun close() {
            done = true
            recognizer?.close()
            recognizer = null
        }

        private fun load(): GestureRecognizer {
            val bytes = File(model).readBytes()
            val buffer = ByteBuffer.allocateDirect(bytes.size).put(bytes).apply { rewind() }
            return GestureRecognizer.createFromOptions(
                activity,
                GestureRecognizer.GestureRecognizerOptions
                    .builder()
                    .setBaseOptions(BaseOptions.builder().setModelAssetBuffer(buffer).build())
                    .setRunningMode(RunningMode.VIDEO)
                    .setNumHands(2)
                    .build(),
            )
        }

        private fun report(found: GestureRecognizerResult, time: Long) {
            val hands =
                found.landmarks().indices.map { i ->
                    mapOf(
                        "points" to found.landmarks()[i].flatMap { listOf(it.x().toDouble(), it.y().toDouble()) }.toDoubleArray(),
                        "world" to
                            found.worldLandmarks()[i]
                                .flatMap { listOf(it.x().toDouble(), it.y().toDouble(), it.z().toDouble()) }
                                .toDoubleArray(),
                        "gesture" to (found.gestures()[i].firstOrNull()?.categoryName() ?: "None"),
                    )
                }
            activity.runOnUiThread { if (worker === thread) sink?.success(mapOf("t" to time, "hands" to hands)) }
        }
    }

    companion object {
        const val PERMISSION = 471
        private const val TAG = "HanziDay"
    }
}
