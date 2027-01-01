import 'dart:convert';
import 'dart:math';
import 'dart:typed_data';

import 'package:flutter/services.dart';

import 'model_file.dart';

/// The lips in one camera picture.
class Lips {
  const Lips({
    required this.taken,
    required this.outer,
    required this.inner,
    required this.pucker,
    required this.width,
    required this.gap,
  });

  final int taken; // milliseconds, the clock of DateTime.now()

  /// The edges of the lips, like in a mirror. (0, 0) is the middle of the mouth
  /// and 1 the distance between the eyes.
  final List<Offset> outer, inner;

  /// How far the lips are pushed forward, 0 to 1, as MediaPipe sees it.
  final double pucker;

  /// The width of the mouth and the gap between the lips, compared with the
  /// distance between the eyes: the same near and far from the phone.
  final double width, gap;

  // Where LipFinder.kt puts the points.
  static const _edge = 20;
  static const _corners = (0, 10), _lips = (25, 35), _eyes = (40, 41);

  /// [points]: 42 x (x, y, z) in pixels.
  factory Lips.fromCamera(int taken, double pucker, List<double> points) {
    double distance((int, int) pair) {
      var sum = 0.0;
      for (var axis = 0; axis < 3; axis++) {
        final d = points[3 * pair.$1 + axis] - points[3 * pair.$2 + axis];
        sum += d * d;
      }
      return sqrt(sum);
    }

    Offset at(int i) => Offset(points[3 * i], points[3 * i + 1]);
    final eyes = distance(_eyes);
    final middle = (at(_corners.$1) + at(_corners.$2)) / 2;
    Offset mirrored(int i) => (at(i) - middle).scale(-1 / eyes, 1 / eyes);
    return Lips(
      taken: taken,
      outer: [for (var i = 0; i < _edge; i++) mirrored(i)],
      inner: [for (var i = _edge; i < 2 * _edge; i++) mirrored(i)],
      pucker: pucker,
      width: distance(_corners) / eyes,
      gap: distance(_lips) / eyes,
    );
  }
}

/// Watches the lips in front of the phone. An interface, so tests do not need a
/// camera.
abstract class LipCamera {
  /// The camera is on while somebody listens. Null: no face in the picture.
  Stream<Lips?> watch({void Function(double part)? onDownload});
}

/// MediaPipe's ready-made face model on the front camera. The Android side runs
/// it: FrontCamera.kt and LipFinder.kt. The pictures are not stored or sent.
class MediaPipeLips implements LipCamera {
  static const channel = EventChannel('hanziday/lips');
  static const file = ModelFile(
    url:
        'https://storage.googleapis.com/mediapipe-models/face_landmarker/'
        'face_landmarker/float16/1/face_landmarker.task',
    sha256Hex:
        '64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff',
    extension: 'task',
  );

  @override
  Stream<Lips?> watch({void Function(double part)? onDownload}) async* {
    final path = await file.get(onDownload: onDownload);
    yield* channel.receiveBroadcastStream(path).map(parse);
  }

  static Lips? parse(Object? event) {
    final map = event! as Map;
    final points = map['points'] as Float64List?;
    if (points == null) return null;
    return Lips.fromCamera(
      map['taken'] as int,
      map['pucker'] as double,
      points,
    );
  }
}

/// Remembers the lips of the last seconds, for the AI server.
class LipTrack {
  static const _memory = 12000; // ms: longer than the longest recording
  static const _resting = 2000; // ms before the recording

  final _lips = <Lips>[];

  void add(Lips lips) {
    _lips
      ..add(lips)
      ..removeWhere((old) => old.taken < lips.taken - _memory);
  }

  /// The field "lips" of POST /api/pronunciation, for a recording from [start]
  /// to [end] (milliseconds). Null: the camera saw no lips.
  ///
  /// The mouth before the recording shows how wide it is at rest, because that
  /// is different for everybody.
  String? toJson(int start, int end) {
    final spoken = _between(start, end);
    if (spoken.isEmpty) return null;
    final before = _between(start - _resting, start);
    final widths = [
      for (final lips in before.length < 5 ? spoken : before) lips.width,
    ]..sort();
    return jsonEncode({
      'resting_width': widths[widths.length ~/ 2],
      'pictures': [
        for (final lips in spoken)
          [(lips.taken - start) / 1000, lips.pucker, lips.width, lips.gap],
      ],
    });
  }

  /// The lips [seconds] after [start], to show them.
  Lips? at(int start, double seconds) {
    final time = start + seconds * 1000;
    Lips? best;
    for (final lips in _lips) {
      if (best == null ||
          (lips.taken - time).abs() < (best.taken - time).abs()) {
        best = lips;
      }
    }
    return best;
  }

  List<Lips> _between(int start, int end) => [
    for (final lips in _lips)
      if (lips.taken >= start && lips.taken <= end) lips,
  ];
}
