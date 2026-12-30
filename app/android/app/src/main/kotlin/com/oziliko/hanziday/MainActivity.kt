package com.oziliko.hanziday

import android.content.pm.PackageManager
import com.oziliko.hanziday.detector.PhotoDetector
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel
import java.util.concurrent.Executors

/** Runs the photo model for lib/services/photo_model.dart, and the hand camera. */
class MainActivity : FlutterActivity() {
    private val worker = Executors.newSingleThreadExecutor()
    private var detector: PhotoDetector? = null // used only by the worker
    private val hands = HandCamera(this)

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        EventChannel(flutterEngine.dartExecutor.binaryMessenger, "hanziday/hands").setStreamHandler(hands)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "hanziday/photo_model")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "load" -> work(result) { load(call.arguments as String) }
                    "detect" -> work(result) { detect(call.arguments as ByteArray) }
                    else -> result.notImplemented()
                }
            }
    }

    override fun onRequestPermissionsResult(code: Int, names: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(code, names, results)
        if (code == HandCamera.PERMISSION) {
            hands.onPermission(results.firstOrNull() == PackageManager.PERMISSION_GRANTED)
        }
    }

    private fun load(path: String) {
        if (detector == null) detector = PhotoDetector(path)
    }

    private fun detect(photo: ByteArray): List<List<Any>> =
        checkNotNull(detector) { "The model is not loaded." }
            .detect(photo)
            .map { listOf(it.label, it.score.toDouble()) }

    /** Not on the screen's thread, or the app would freeze for half a second. */
    private fun work(result: MethodChannel.Result, task: () -> Any?) {
        worker.execute {
            val answer = runCatching(task)
            runOnUiThread {
                answer
                    .onSuccess { result.success(if (it == Unit) null else it) }
                    .onFailure { result.error("photo_model", it.toString(), null) }
            }
        }
    }

    override fun onDestroy() {
        hands.stop()
        worker.execute { detector?.close() }
        worker.shutdown()
        super.onDestroy()
    }
}
