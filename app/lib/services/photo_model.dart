import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:path_provider/path_provider.dart';

import '../models/word.dart';

/// Finds the word for a photo on the phone itself. An interface, so tests do
/// not need the model.
abstract class PhotoModel {
  /// Up to three words, best first (empty: nothing found). [onDownload] is
  /// called with 0 to 1 while the model is downloaded, only the first time.
  Future<List<Guess>> recognize(
    Uint8List photo, {
    void Function(double part)? onDownload,
  });
}

/// RT-DETRv2, a ready-made transformer (Hugging Face, Apache 2.0). The Android
/// side runs it: detector/PhotoDetector.kt. The photo never leaves the phone.
class RtDetrModel implements PhotoModel {
  RtDetrModel({http.Client? client, this.folder})
    : _client = client ?? http.Client();

  static const channel = MethodChannel('hanziday/photo_model');
  static const wordsShown = 3;

  /// A fixed version, so the model can't change unnoticed.
  static final source = Uri.parse(
    'https://huggingface.co/onnx-community/rtdetr_v2_r18vd-ONNX/resolve/'
    '936f90b6a476c6da4dfe053fc521af55285976ba/onnx/model_fp16.onnx',
  );
  static const sha256Hex =
      '2922e7137689ac648cd99f0aa33b885d681fd981302ac5c77ed9a4ee946eaa36';
  static const _patience = Duration(seconds: 20);

  final http.Client _client;
  final Directory? folder; // for tests

  Future<List<Guess>>? _words;

  @override
  Future<List<Guess>> recognize(
    Uint8List photo, {
    void Function(double part)? onDownload,
  }) async {
    final words = await (_words ??= _start(onDownload));
    final found = await channel.invokeListMethod<List<Object?>>(
      'detect',
      photo,
    );
    return [
      for (final [label as int, score as double] in found!.take(wordsShown))
        words[label].withScore(score),
    ];
  }

  /// The word list, once the model is loaded. After a failure the next photo
  /// tries again.
  Future<List<Guess>> _start(void Function(double part)? onDownload) async {
    try {
      final file = await _file(onDownload);
      await channel.invokeMethod<void>('load', file.path);
      final list = jsonDecode(
        await rootBundle.loadString('assets/photo_words.json'),
      );
      return [
        for (final word in list as List)
          Guess.fromJson(word as Map<String, dynamic>),
      ];
    } catch (_) {
      _words = null;
      rethrow;
    }
  }

  Future<File> _file(void Function(double part)? onDownload) async {
    final place = folder ?? await getApplicationSupportDirectory();
    final file = File('${place.path}/${sha256Hex.substring(0, 12)}.onnx');
    if (file.existsSync()) return file;

    final part = File('${file.path}.part');
    final sink = part.openWrite();
    try {
      final response = await _client
          .send(http.Request('GET', source))
          .timeout(_patience);
      if (response.statusCode != 200) {
        throw HttpException('status ${response.statusCode}', uri: source);
      }
      final size = response.contentLength ?? 0;
      var received = 0;
      Digest? digest;
      final hash = sha256.startChunkedConversion(
        ChunkedConversionSink.withCallback((all) => digest = all.single),
      );
      await for (final bytes in response.stream.timeout(_patience)) {
        sink.add(bytes);
        hash.add(bytes);
        received += bytes.length;
        if (size > 0) onDownload?.call(received / size);
      }
      hash.close();
      await sink.close();
      if (digest.toString() != sha256Hex) {
        throw const FormatException('The model file is damaged.');
      }
      return await part.rename(file.path); // appears only when complete
    } catch (_) {
      await sink.close();
      if (part.existsSync()) part.deleteSync();
      rethrow;
    }
  }
}
