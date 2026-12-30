import 'package:google_mlkit_digital_ink_recognition/google_mlkit_digital_ink_recognition.dart'
    as mlkit;

/// A point of a written stroke and the time it was drawn (milliseconds).
typedef InkPoint = ({double x, double y, int t});

/// Reads handwritten characters. An interface, so the strokes can come from a
/// finger on the screen or later from a hand in front of the camera, and so
/// tests do not need the model.
abstract class HandwritingRecognizer {
  /// The most likely texts, best first.
  Future<List<String>> recognize(
    List<List<InkPoint>> strokes, {
    required double size,
  });
}

/// Google ML Kit Digital Ink Recognition: a ready-made model that runs on the
/// phone and uses the strokes and their order, not a picture of the result.
class MlKitHandwriting implements HandwritingRecognizer {
  static const _language = 'zh-Hani-CN';

  final _models = mlkit.DigitalInkRecognizerModelManager();
  final _recognizer = mlkit.DigitalInkRecognizer(languageCode: _language);
  bool _ready = false;

  @override
  Future<List<String>> recognize(
    List<List<InkPoint>> strokes, {
    required double size,
  }) async {
    if (!_ready) {
      // Only the first time: the model (about 20 MB) comes from Google.
      _ready =
          await _models.isModelDownloaded(_language) ||
          await _models.downloadModel(_language, isWifiRequired: false);
      if (!_ready) throw StateError('The handwriting model is not available.');
    }
    final ink = mlkit.Ink()
      ..strokes = [
        for (final stroke in strokes)
          mlkit.Stroke()
            ..points = [
              for (final p in stroke) mlkit.StrokePoint(x: p.x, y: p.y, t: p.t),
            ],
      ];
    final candidates = await _recognizer.recognize(
      ink,
      context: mlkit.DigitalInkRecognitionContext(
        writingArea: mlkit.WritingArea(width: size, height: size),
      ),
    );
    return [for (final c in candidates) c.text];
  }
}
