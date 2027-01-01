package com.oziliko.hanziday

import android.content.Context
import com.google.mediapipe.framework.image.MPImage
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.gesturerecognizer.GestureRecognizer

/** Up to two hands, for lib/services/hands.dart. */
class HandFinder(
    context: Context,
    model: BaseOptions,
) : Finder {
    private val recognizer =
        GestureRecognizer.createFromOptions(
            context,
            GestureRecognizer.GestureRecognizerOptions
                .builder()
                .setBaseOptions(model)
                .setRunningMode(RunningMode.VIDEO)
                .setNumHands(2)
                .build(),
        )

    override fun find(
        picture: MPImage,
        time: Long,
    ): Map<String, Any> {
        val found = recognizer.recognizeForVideo(picture, time)
        val hands =
            found.landmarks().indices.map { i ->
                mapOf(
                    "points" to found.landmarks()[i].flatMap { listOf(it.x().toDouble(), it.y().toDouble()) }.toDoubleArray(),
                    "world" to
                        found
                            .worldLandmarks()[i]
                            .flatMap { listOf(it.x().toDouble(), it.y().toDouble(), it.z().toDouble()) }
                            .toDoubleArray(),
                    "gesture" to (found.gestures()[i].firstOrNull()?.categoryName() ?: "None"),
                )
            }
        return mapOf("hands" to hands)
    }

    override fun close() = recognizer.close()
}
