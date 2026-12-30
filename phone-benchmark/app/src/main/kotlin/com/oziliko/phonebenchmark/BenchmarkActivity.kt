package com.oziliko.phonebenchmark

import ai.onnxruntime.OrtSession
import android.app.Activity
import android.graphics.ImageDecoder
import android.os.Bundle
import android.view.WindowManager
import android.widget.TextView
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.core.Delegate
import com.google.mediapipe.tasks.vision.objectdetector.ObjectDetector
import com.oziliko.hanziday.detector.PhotoDetector
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.nio.ByteBuffer
import java.util.concurrent.Executors
import org.json.JSONArray
import org.json.JSONObject

/**
 * Runs one model on a folder of photos and writes what it found and how long it
 * took, from the JPEG file to the answer. run.py starts it for each model:
 *
 *     --es run <file name of the result> --es engine onnx|mediapipe|server
 *     --es model <file, or address> --es photos <folder>
 *     --es runtime cpu|xnnpack|nnapi|gpu --ei threads 4
 */
class BenchmarkActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val text = TextView(this).apply { textSize = 20f; setPadding(48, 160, 48, 48) }
        setContentView(text)
        val folder = getExternalFilesDir(null)!! // made here, so run.py can fill it
        val name = intent.getStringExtra("run") ?: return
        Executors.newSingleThreadExecutor().execute {
            val result = JSONObject()
            try {
                val start = System.nanoTime()
                val detect = detector(folder)
                result.put("load_ms", milliseconds(start))
                val photos = File(folder, intent.getStringExtra("photos")!!).listFiles()!!.sorted()
                repeat(3) { detect(photos[0].readBytes()) } // warm-up
                val answers = JSONArray()
                photos.forEachIndexed { i, photo ->
                    val jpeg = photo.readBytes()
                    val begin = System.nanoTime()
                    val found = detect(jpeg)
                    answers.put(
                        JSONObject()
                            .put("file", photo.name)
                            .put("ms", milliseconds(begin))
                            .put("found", JSONArray(found.map { JSONArray(listOf(it.first, it.second)) })),
                    )
                    if (i % 10 == 0) runOnUiThread { text.text = "$name\n${i + 1} of ${photos.size}" }
                }
                result.put("answers", answers)
            } catch (error: Throwable) { // also missing native code
                result.put("error", error.toString())
            }
            File(folder, "$name.part").apply {
                writeText(result.toString())
                renameTo(File(folder, "$name.json")) // appears only when complete
            }
            runOnUiThread { text.text = "$name\ndone" }
        }
    }

    private fun milliseconds(since: Long) = (System.nanoTime() - since) / 1e6

    /** Photo file -> (label, score), best first. */
    private fun detector(folder: File): (ByteArray) -> List<Pair<Any, Double>> {
        val model = intent.getStringExtra("model")!!
        val runtime = intent.getStringExtra("runtime") ?: "cpu"
        return when (intent.getStringExtra("engine")) {
            "onnx" -> {
                val threads = intent.getIntExtra("threads", 4)
                val options = OrtSession.SessionOptions()
                options.setIntraOpNumThreads(if (runtime == "xnnpack") 1 else threads)
                if (runtime == "xnnpack") options.addXnnpack(mapOf("intra_op_num_threads" to "$threads"))
                if (runtime == "nnapi") options.addNnapi()
                val detector = PhotoDetector(File(folder, model).path, options)
                return { jpeg -> detector.detect(jpeg).map { it.label to it.score.toDouble() } }
            }

            "mediapipe" -> {
                val bytes = File(folder, model).readBytes()
                val buffer = ByteBuffer.allocateDirect(bytes.size).put(bytes).apply { rewind() }
                val base = BaseOptions.builder().setModelAssetBuffer(buffer)
                if (runtime == "gpu") base.setDelegate(Delegate.GPU)
                val detector =
                    ObjectDetector.createFromOptions(
                        this,
                        ObjectDetector.ObjectDetectorOptions
                            .builder()
                            .setBaseOptions(base.build())
                            .setScoreThreshold(0.3f)
                            .build(),
                    )
                return { jpeg ->
                    val source = ImageDecoder.createSource(ByteBuffer.wrap(jpeg))
                    val bitmap =
                        ImageDecoder.decodeBitmap(source) { decoder, _, _ ->
                            decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
                        }
                    detector.detect(BitmapImageBuilder(bitmap).build()).detections()
                        .map { it.categories()[0] }
                        .map { it.categoryName() to it.score().toDouble() }
                        .sortedByDescending { it.second }
                }
            }

            else -> { jpeg -> askServer(model, jpeg) }
        }
    }

    /** The way HanziDay does it now: send the photo to the PC over Wi-Fi. */
    private fun askServer(address: String, jpeg: ByteArray): List<Pair<Any, Double>> {
        val line = "benchmark"
        val connection = URL(address).openConnection() as HttpURLConnection
        connection.doOutput = true
        connection.connectTimeout = 5000
        connection.setRequestProperty("Content-Type", "multipart/form-data; boundary=$line")
        connection.outputStream.use {
            it.write(
                (
                    "--$line\r\nContent-Disposition: form-data; name=\"image\"; filename=\"photo.jpg\"\r\n" +
                        "Content-Type: image/jpeg\r\n\r\n"
                ).toByteArray(),
            )
            it.write(jpeg)
            it.write("\r\n--$line--\r\n".toByteArray())
        }
        val guesses = JSONObject(connection.inputStream.reader().readText()).getJSONArray("guesses")
        return (0 until guesses.length())
            .map { guesses.getJSONObject(it) }
            .map { it.getString("label") to it.getDouble("score") }
    }
}
