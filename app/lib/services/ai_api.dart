import 'dart:typed_data';

import 'package:http/http.dart' as http;

import '../models/lesson.dart';
import '../models/results.dart';
import '../models/word.dart';
import 'api_client.dart';

/// The Flask server with the AI models, on the computer in the same network.
class AiApi extends ApiClient {
  AiApi({required super.baseUrl, super.client}) : super(name: 'the AI server');

  static const _slow = Duration(seconds: 40);

  /// The voice does not change, so a word is fetched only once.
  final Map<String, Uint8List> _voices = {};

  /// Photo -> up to three Chinese words, best first (empty: nothing found).
  Future<List<Guess>> recognize(Uint8List photo) async {
    final request = http.MultipartRequest('POST', url('/api/recognize'))
      ..files.add(
        http.MultipartFile.fromBytes('image', photo, filename: 'photo.jpg'),
      );
    final body = ApiClient.decode<Map<String, dynamic>>(
      await send(request, timeout: _slow),
    );
    return [
      for (final g in body['guesses'] as List)
        Guess.fromJson(g as Map<String, dynamic>),
    ];
  }

  Future<Lesson> lesson(String word) async => Lesson.fromJson(
    ApiClient.decode(await json('GET', '/api/lesson', query: {'word': word})),
  );

  /// A native voice saying the text, as a WAV file.
  Future<Uint8List> speak(String text) async => _voices[text] ??= (await json(
    'GET',
    '/api/speak',
    query: {'word': text},
    timeout: _slow,
  )).bodyBytes;

  Future<PronunciationResult> checkPronunciation(
    String word,
    Uint8List wav,
  ) async {
    final request = http.MultipartRequest('POST', url('/api/pronunciation'))
      ..fields['word'] = word
      ..files.add(
        http.MultipartFile.fromBytes('audio', wav, filename: 'recording.wav'),
      );
    return PronunciationResult.fromJson(
      ApiClient.decode(await send(request, timeout: _slow)),
    );
  }
}
