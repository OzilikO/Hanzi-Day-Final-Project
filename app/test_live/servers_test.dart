// The whole learning loop against the two real servers, with the app's own
// code: sign up -> photo -> save -> lesson -> say it -> review -> delete.
//
//   flutter test test_live --dart-define=AI_URL=http://localhost:5000
//                          --dart-define=CLOUD_URL=http://localhost:8000
//
// Not part of "flutter test", because it needs both servers (and the Azure key
// of the AI server). It makes its own account and deletes it at the end.
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:flutter_test/flutter_test.dart';
import 'package:hanziday/models/word.dart';
import 'package:hanziday/services/ai_api.dart';
import 'package:hanziday/services/api_client.dart';
import 'package:hanziday/services/cloud_api.dart';
import 'package:hanziday/services/device_store.dart';
import 'package:hanziday/state/app_state.dart';
import 'package:hanziday/ui/strokes.dart';

import '../test/fakes.dart';

Matcher refusedWith(int status) =>
    throwsA(isA<ApiException>().having((e) => e.statusCode, 'status', status));

void main() {
  final ai = AiApi(baseUrl: DeviceStore.defaultAiUrl);
  final cloud = CloudApi(baseUrl: DeviceStore.defaultCloudUrl);

  test('learn a word from a photo', () async {
    final random = Random.secure();
    final username = 'live-${random.nextInt(1 << 32)}';
    final password = base64Url.encode(
      List.generate(18, (_) => random.nextInt(256)),
    );
    final profile = await cloud.signUp(
      username: username,
      password: password,
      displayName: '小明',
      level: 'beginner',
      avatar: 'tiger',
    );
    expect(profile.displayName, '小明');
    expect((await cloud.updateProfile({'daily_goal': 10})).dailyGoal, 10);

    // Photo -> word -> notebook.
    final photo = await File('../ai-server/tests/data/cup.jpg').readAsBytes();
    final guess = (await ai.recognize(photo)).first;
    expect(guess.han, '杯子');
    expect(guess.category, isNotEmpty);
    final word = await cloud.saveWord(guess, photo: photo);
    expect(word.hasPhoto, isTrue);
    final photoUrl = Uri.parse(cloud.photoUrl(word.id));
    Future<int> photoStatus(Map<String, String> headers) async {
      final request = await HttpClient().getUrl(photoUrl);
      headers.forEach(request.headers.set);
      return (await request.close()).statusCode;
    }

    expect(await photoStatus(cloud.headers), 200);
    expect(await photoStatus({}), 401);

    // Another user must not see it.
    final other = CloudApi(baseUrl: cloud.baseUrl);
    await other.signUp(
      username: '$username-b',
      password: password,
      displayName: '',
      level: 'beginner',
      avatar: 'tiger',
    );
    expect(await other.words(), isEmpty);
    await expectLater(other.review(word.id, 'good'), refusedWith(404));
    await other.deleteAccount(password);

    // The native voice must pass its own pronunciation check.
    final lesson = await ai.lesson(word.han);
    expect(lesson.example!.han, contains('杯子'));
    expect(await ai.speak(lesson.example!.han), isNotEmpty);
    final result = await ai.checkPronunciation(
      word.han,
      await ai.speak(word.han),
    );
    expect(result.status, 'good');
    await cloud.savePractice(
      word.id,
      kind: 'pronunciation',
      score: result.score,
      details: [
        for (final s in result.syllables) {'han': s.han, 'score': s.score},
      ],
    );

    // Review: "again" stays due soon, "easy" moves it away.
    expect(await cloud.reviews(), hasLength(1));
    final again = await cloud.review(word.id, 'again');
    expect(again.intervals.keys, ['again', 'hard', 'good', 'easy']);
    await cloud.review(word.id, 'easy');
    expect(await cloud.reviews(), isEmpty);

    final progress = await cloud.progress();
    expect(progress.totalWords, 1);
    expect(progress.streak, 1);
    expect(progress.pronunciationAverage, result.score);
    expect(progress.interests.single.$1, guess.category);

    await cloud.logOut();
    await expectLater(cloud.words(), refusedWith(401));
    await cloud.logIn(username, password);
    await cloud.deleteAccount(password);
    await expectLater(cloud.logIn(username, password), refusedWith(401));
  }, timeout: const Timeout(Duration(minutes: 2)));

  test('the tutor plans with the real words of a learner', () async {
    final random = Random.secure();
    final password = base64Url.encode(
      List.generate(18, (_) => random.nextInt(256)),
    );
    final state = AppState(
      store: FakeStore(),
      cloud: CloudApi(baseUrl: cloud.baseUrl),
      ai: ai,
      voice: FakeVoice(),
      handwriting: FakeHandwriting(),
      photoModel: FakePhotoModel(),
      handCamera: FakeHandCamera(),
      lipCamera: FakeLipCamera(),
    );
    await state.signUp(
      username: 'live-${random.nextInt(1 << 32)}',
      password: password,
      displayName: '',
      level: 'beginner',
      avatar: 'tiger',
    );
    await state.loadPlan();
    expect(state.planError, isNull);
    expect(state.stepsToDo, isNotEmpty);
    expect(state.stepsToDo.every((step) => step.kind == 'find'), isTrue);

    final photo = await File('../ai-server/tests/data/cup.jpg').readAsBytes();
    final cup = (await ai.recognize(photo)).first;
    final word = await state.saveWord(cup, photo: photo);
    expect(state.stepsToDo.where((step) => step.word == cup.han), isEmpty);

    // Another word is not a bad score for this one, but no score.
    await expectLater(
      ai.checkPronunciation(cup.han, await ai.speak('苹果')),
      refusedWith(422),
    );

    await state.loadPlan();
    expect(state.planError, isNull);
    expect(state.stepsToDo.map((step) => step.kind), contains('review'));
    await state.cloud.review(word.id, 'easy');
    await state.refresh();
    expect(state.stepsToDo.map((step) => step.kind), isNot(contains('review')));
    await state.cloud.deleteAccount(password);
  }, timeout: const Timeout(Duration(minutes: 4)));

  test('every word has a lesson that can be drawn', () async {
    final words = jsonDecode(
      await File('../ai-server/recognition/coco_words.json').readAsString(),
    ) as Map<String, dynamic>;
    for (final entry in words.values.cast<Map<String, dynamic>>()) {
      final guess = Guess.fromJson({'label': '', 'score': 1, ...entry});
      final lesson = await ai.lesson(guess.han);
      expect(lesson.example, isNotNull, reason: guess.han);
      for (final character in lesson.characters) {
        final shapes = StrokeShapes(character);
        expect(shapes.outlines, isNotEmpty, reason: character.han);
        expect(shapes.outlines.length, character.medians.length);
      }
    }
  }, timeout: const Timeout(Duration(minutes: 2)));
}
