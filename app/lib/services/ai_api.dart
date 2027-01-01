import 'dart:typed_data';

import 'package:http/http.dart' as http;

import '../models/lesson.dart';
import '../models/results.dart';
import '../models/tutor.dart';
import '../models/word.dart';
import 'api_client.dart';

/// The Flask server with the AI models, on the computer in the same network.
class AiApi extends ApiClient {
  AiApi({required super.baseUrl, super.client}) : super(name: 'the AI server');

  static const _slow = Duration(seconds: 40);

  /// The tutor looks several things up before it answers.
  static const _agent = Duration(seconds: 90);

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

  /// A photo of [han] written on paper.
  Future<WritingPhoto> readHandwriting(String han, Uint8List photo) async {
    final request = http.MultipartRequest('POST', url('/api/handwriting'))
      ..fields['han'] = han
      ..files.add(
        http.MultipartFile.fromBytes('image', photo, filename: 'photo.jpg'),
      );
    return WritingPhoto.fromJson(
      ApiClient.decode(await send(request, timeout: _slow)),
    );
  }

  Future<Lesson> lesson(String word) async => Lesson.fromJson(
    ApiClient.decode(await json('GET', '/api/lesson', query: {'word': word})),
  );

  /// The Chinese word for an English one.
  Future<String> translate(String english) async =>
      ApiClient.decode<Map<String, dynamic>>(
            await json(
              'GET',
              '/api/translate',
              query: {'text': english},
              timeout: _slow,
            ),
          )['han']
          as String;

  /// A native voice saying the text, as a WAV file.
  Future<Uint8List> speak(String text) async => _voices[text] ??= (await json(
    'GET',
    '/api/speak',
    query: {'word': text},
    timeout: _slow,
  )).bodyBytes;

  /// [learner] is the learner's words and progress, without a name.
  Future<TutorPlan> tutorPlan(Map<String, Object?> learner) async =>
      TutorPlan.fromJson(
        ApiClient.decode(
          await json(
            'POST',
            '/api/tutor/plan',
            body: {'learner': learner},
            timeout: _agent,
          ),
        ),
      );

  Future<String> tutorChat(
    Map<String, Object?> learner,
    List<ChatMessage> messages,
  ) async {
    final response = await json(
      'POST',
      '/api/tutor/chat',
      body: {'learner': learner, 'messages': messages},
      timeout: _agent,
    );
    return ApiClient.decode<Map<String, dynamic>>(response)['reply'] as String;
  }

  Future<PronunciationResult> checkPronunciation(
    String word,
    Uint8List wav, {
    String? lips, // see LipTrack.toJson
  }) async {
    final request = http.MultipartRequest('POST', url('/api/pronunciation'))
      ..fields['word'] = word
      ..fields.addAll({'lips': ?lips})
      ..files.add(
        http.MultipartFile.fromBytes('audio', wav, filename: 'recording.wav'),
      );
    return PronunciationResult.fromJson(
      ApiClient.decode(await send(request, timeout: _slow)),
    );
  }
}
