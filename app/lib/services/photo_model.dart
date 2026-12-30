import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;

import '../models/word.dart';
import 'model_file.dart';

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
  RtDetrModel({this.client, this.folder});

  static const channel = MethodChannel('hanziday/photo_model');
  static const wordsShown = 3;
  static const file = ModelFile(
    url:
        'https://huggingface.co/onnx-community/rtdetr_v2_r18vd-ONNX/resolve/'
        '936f90b6a476c6da4dfe053fc521af55285976ba/onnx/model_fp16.onnx',
    sha256Hex:
        '2922e7137689ac648cd99f0aa33b885d681fd981302ac5c77ed9a4ee946eaa36',
    extension: 'onnx',
  );

  final http.Client? client; // these two are for tests
  final Directory? folder;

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
      final path = await file.get(
        onDownload: onDownload,
        folder: folder,
        client: client,
      );
      await channel.invokeMethod<void>('load', path);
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
}
