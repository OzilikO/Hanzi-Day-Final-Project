import 'dart:math';
import 'dart:typed_data';

import 'package:flutter/services.dart';

import 'model_file.dart';

/// One hand in a camera picture: 21 points from the wrist (0) to the tip of
/// the little finger (20), as MediaPipe numbers them.
class Hand {
  const Hand({
    required this.points,
    required this.gesture,
    required this.reach,
  });

  static const wrist = 0, indexTip = 8;

  /// From the top left (0, 0) to the bottom right (1, 1), like in a mirror.
  final List<Offset> points;

  /// MediaPipe's name, e.g. "Closed_Fist", "Open_Palm", or "None".
  final String gesture;

  /// How far the finger tips are from their knuckles, on average of the four
  /// fingers (without the thumb). 1 is the length of the palm.
  final double reach;

  /// true: closed, false: open, null: something between. MediaPipe names the
  /// gesture only when it sees the hand from the front, so the fingers decide
  /// at an angle. Measured in 12 poses of a hand: closed up to 0.48, open from
  /// 0.61 (docs/report-notes.md).
  bool? get closed => switch (gesture) {
    'Closed_Fist' => true,
    'Open_Palm' => false,
    _ when reach < 0.5 => true,
    _ when reach > 0.6 => false,
    _ => null,
  };

  /// [flat]: 21 x (x, y) in the camera picture, not mirrored. [world]: 21 x
  /// (x, y, z) in meters, so a finger that points at the camera is not "short".
  factory Hand.fromCamera(
    List<double> flat,
    List<double> world,
    String gesture,
  ) {
    double distance(int a, int b) {
      var sum = 0.0;
      for (var axis = 0; axis < 3; axis++) {
        final d = world[3 * a + axis] - world[3 * b + axis];
        sum += d * d;
      }
      return sqrt(sum);
    }

    var tips = 0.0;
    for (final knuckle in const [5, 9, 13, 17]) {
      tips += distance(knuckle + 3, knuckle);
    }

    return Hand(
      points: [
        for (var i = 0; i < 21; i++) Offset(1 - flat[2 * i], flat[2 * i + 1]),
      ],
      gesture: gesture,
      reach: tips / 4 / distance(wrist, 9),
    );
  }
}

/// The hands in one camera picture, taken at [t] (milliseconds).
typedef HandsPicture = ({List<Hand> hands, int t});

/// Watches the hands in front of the phone. An interface, so tests do not need
/// a camera.
abstract class HandCamera {
  /// The camera is on while somebody listens.
  Stream<HandsPicture> watch({void Function(double part)? onDownload});
}

/// MediaPipe's ready-made gesture recognizer on the front camera. The Android
/// side runs it: FrontCamera.kt and HandFinder.kt. The pictures are not stored or sent anywhere.
class MediaPipeHands implements HandCamera {
  static const channel = EventChannel('hanziday/hands');
  static const file = ModelFile(
    url:
        'https://storage.googleapis.com/mediapipe-models/gesture_recognizer/'
        'gesture_recognizer/float16/1/gesture_recognizer.task',
    sha256Hex:
        '97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482',
    extension: 'task',
  );

  @override
  Stream<HandsPicture> watch({void Function(double part)? onDownload}) async* {
    final path = await file.get(onDownload: onDownload);
    yield* channel.receiveBroadcastStream(path).map(parse);
  }

  static HandsPicture parse(Object? event) {
    final map = event! as Map;
    return (
      t: map['t'] as int,
      hands: [
        for (final hand in map['hands'] as List)
          Hand.fromCamera(
            (hand as Map)['points'] as Float64List,
            hand['world'] as Float64List,
            hand['gesture'] as String,
          ),
      ],
    );
  }
}
