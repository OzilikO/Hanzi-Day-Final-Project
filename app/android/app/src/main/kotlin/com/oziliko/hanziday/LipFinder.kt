package com.oziliko.hanziday

import android.content.Context
import com.google.mediapipe.framework.image.MPImage
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.facelandmarker.FaceLandmarker

/** The lips of one face, for lib/services/lips.dart. */
class LipFinder(
    context: Context,
    model: BaseOptions,
) : Finder {
    private val landmarker =
        FaceLandmarker.createFromOptions(
            context,
            FaceLandmarker.FaceLandmarkerOptions
                .builder()
                .setBaseOptions(model)
                .setRunningMode(RunningMode.VIDEO)
                .setNumFaces(1)
                .setOutputFaceBlendshapes(true)
                .build(),
        )

    /** Empty when there is no face. Otherwise the POINTS as x, y, z in pixels. */
    override fun find(
        picture: MPImage,
        time: Long,
    ): Map<String, Any> {
        val found = landmarker.detectForVideo(picture, time)
        val face = found.faceLandmarks().firstOrNull() ?: return emptyMap()
        val shapes = found.faceBlendshapes().get().first()
        return mapOf(
            "pucker" to shapes.first { it.categoryName() == "mouthPucker" }.score().toDouble(),
            "points" to
                POINTS
                    .flatMap {
                        val point = face[it]
                        listOf(
                            point.x().toDouble() * picture.width,
                            point.y().toDouble() * picture.height,
                            point.z().toDouble() * picture.width, // the model's scale for z
                        )
                    }.toDoubleArray(),
        )
    }

    override fun close() = landmarker.close()

    private companion object {
        /** The outer edge of the lips, the inner edge, the outer corners of the eyes. */
        val POINTS =
            listOf(61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185) +
                listOf(78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308, 415, 310, 311, 312, 13, 82, 81, 80, 191) +
                listOf(33, 263)
    }
}
