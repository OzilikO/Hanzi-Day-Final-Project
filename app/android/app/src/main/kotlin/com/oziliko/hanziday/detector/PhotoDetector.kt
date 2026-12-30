package com.oziliko.hanziday.detector

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import kotlin.math.exp

/** A kind of object in the photo: its number in the COCO list, and how sure. */
data class Found(val label: Int, val score: Float)

/**
 * Finds the objects in a photo on the phone itself, with RT-DETRv2 (a
 * transformer) and ONNX Runtime. It does the same steps as the AI server:
 * make the photo 640 x 640, run the model, keep the objects it is sure about.
 */
class PhotoDetector(
    modelPath: String,
    options: OrtSession.SessionOptions = defaultOptions(),
) : AutoCloseable {
    private val environment = OrtEnvironment.getEnvironment()
    private val session = environment.createSession(modelPath, options)
    private val pixels = IntArray(SIDE * SIDE)
    private val input: FloatBuffer =
        ByteBuffer
            .allocateDirect(3 * SIDE * SIDE * Float.SIZE_BYTES)
            .order(ByteOrder.nativeOrder())
            .asFloatBuffer()

    /** Every kind of object once, best first. [jpeg] is the photo file. */
    @Synchronized
    fun detect(jpeg: ByteArray): List<Found> {
        fill(decode(jpeg))
        val shape = longArrayOf(1, 3, SIDE.toLong(), SIDE.toLong())
        OnnxTensor.createTensor(environment, input, shape).use { photo ->
            session.run(mapOf("pixel_values" to photo), setOf("logits")).use { result ->
                return read((result[0] as OnnxTensor).floatBuffer)
            }
        }
    }

    /** ImageDecoder also turns photos that the camera saved sideways. */
    private fun decode(jpeg: ByteArray): Bitmap =
        ImageDecoder.decodeBitmap(ImageDecoder.createSource(ByteBuffer.wrap(jpeg))) { decoder, _, _ ->
            decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE // readable pixels
            decoder.setTargetSize(SIDE, SIDE)
        }

    /** First all red values, then green, then blue, from 0 to 1. */
    private fun fill(bitmap: Bitmap) {
        bitmap.getPixels(pixels, 0, SIDE, 0, 0, SIDE, SIDE)
        bitmap.recycle()
        val plane = SIDE * SIDE
        for (i in 0 until plane) {
            val color = pixels[i]
            input.put(i, (color shr 16 and 0xFF) / 255f)
            input.put(plane + i, (color shr 8 and 0xFF) / 255f)
            input.put(2 * plane + i, (color and 0xFF) / 255f)
        }
    }

    /** 300 places in the photo x 80 kinds of objects. */
    private fun read(logits: FloatBuffer): List<Found> {
        val best = FloatArray(LABELS) { Float.NEGATIVE_INFINITY }
        for (i in 0 until logits.limit()) {
            best[i % LABELS] = maxOf(best[i % LABELS], logits.get(i))
        }
        return best
            .mapIndexed { label, logit -> Found(label, 1 / (1 + exp(-logit))) }
            .filter { it.score > MIN_SCORE }
            .sortedByDescending { it.score }
    }

    override fun close() = session.close()

    companion object {
        const val SIDE = 640
        const val LABELS = 80
        const val MIN_SCORE = 0.3f // as on the server

        fun defaultOptions() = OrtSession.SessionOptions().apply { setIntraOpNumThreads(4) }
    }
}
