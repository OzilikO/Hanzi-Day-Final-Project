import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:hanziday/models/lesson.dart';
import 'package:hanziday/models/word.dart';
import 'package:hanziday/services/api_client.dart';
import 'package:hanziday/services/device_store.dart';
import 'package:hanziday/state/app_state.dart';
import 'package:hanziday/services/stroke_check.dart';
import 'package:hanziday/ui/strokes.dart';
import 'package:hanziday/ui/writing_page.dart';

import 'fakes.dart';

void main() {
  test('server addresses are completed and checked', () {
    expect(
      normalizeServerUrl(' 192.168.1.39:5000/ '),
      'http://192.168.1.39:5000',
    );
    expect(
      normalizeServerUrl('https://a.example.com/x'),
      'https://a.example.com',
    );
    expect(normalizeServerUrl(''), isNull);
    expect(normalizeServerUrl('ftp://a'), isNull);
  });

  test('words are found by characters, plain pinyin and meaning', () {
    final cup = SavedWord.fromJson(FakeServers.word(1, '杯子', 'bēizi', 'cup'));
    for (final query in ['杯', 'beizi', 'BĒI', 'cup', '']) {
      expect(cup.matches(query), isTrue, reason: query);
    }
    expect(cup.matches('apple'), isFalse);
    expect(plainPinyin('hónglǜdēng'), 'hongludeng');
  });

  group('state', () {
    test('without a saved token the learner must log in', () async {
      final app = TestApp();
      await app.state.start();
      expect(app.state.session, Session.loggedOut);
      expect(app.servers.requests, isEmpty);
    });

    test('a login is kept on the phone, the password is not', () async {
      final app = TestApp();
      await app.state.start();
      await app.state.logIn('ozan', 'right-password');
      expect(app.state.session, Session.loggedIn);
      expect(app.state.profile!.displayName, 'Ozan');
      expect(app.store.token, 'secret');
    });

    test('a wrong password gives the server’s message', () async {
      final app = TestApp();
      await app.state.start();
      await expectLater(
        app.state.logIn('ozan', 'wrong'),
        throwsA(
          isA<ApiException>().having(
            (e) => e.message,
            'message',
            'Wrong user name or password.',
          ),
        ),
      );
      expect(app.state.session, Session.loggedOut);
      expect(app.store.token, isNull);
    });

    test('an ended token logs out and forgets the words', () async {
      final app = TestApp(token: 'secret');
      app.servers.words = [FakeServers.word(1, '杯子', 'bēizi', 'cup')];
      await app.state.start();
      expect(app.state.words, hasLength(1));
      app.servers.tokenEnded = true;
      await app.state.refresh();
      expect(app.state.session, Session.loggedOut);
      expect(app.state.words, isEmpty);
      expect(app.store.token, isNull);
    });

    test('offline keeps the login and explains the problem', () async {
      final app = TestApp(token: 'secret')..servers.offline = true;
      await app.state.start();
      expect(app.state.session, Session.loggedIn);
      expect(app.state.error, contains('Can’t reach the cloud server'));
      expect(app.store.token, 'secret');
    });

    test('the token is not sent to the AI server', () async {
      final app = TestApp(token: 'secret');
      await app.state.start();
      await app.state.speak('杯子');
      await app.state.speak('杯子');
      final speak = app.servers.requests.where((r) => r.url.host == 'ai');
      expect(speak, hasLength(1)); // the second time from memory
      expect(speak.single.headers, isNot(contains('Authorization')));
      expect(app.voice.played, hasLength(2));
    });

    test('a photo is saved with its word', () async {
      final app = TestApp(token: 'secret');
      await app.state.start();
      app.servers.words = [FakeServers.word(7, '杯子', 'bēizi', 'cup')];
      const guess = Guess(han: '杯子', pinyin: 'bēizi', english: 'cup');
      // The fake has no answer for a new word, so only look at the request.
      await expectLater(
        app.state.saveWord(guess, photo: Uint8List.fromList([9, 9])),
        throwsA(isA<ApiException>()),
      );
      final body = utf8.decode(
        app.servers.last('/api/words').bodyBytes,
        allowMalformed: true,
      );
      expect(body, contains('杯子'));
      expect(body, contains('name="photo"'));
    });
  });

  group('writing', () {
    final character = CharacterInfo.fromJson(
      (FakeServers.lesson('杯')['characters'] as List).single
          as Map<String, dynamic>,
    );

    test('outlines are flipped to the coordinates of the screen', () {
      final bounds = StrokeShapes(character).outlines.first.getBounds();
      expect((bounds.top, bounds.bottom), (400, 460));
      expect((bounds.left, bounds.right), (100, 900));
      expect(() => parseOutline('M 1 2 A 3 4'), throwsFormatException);
    });

    test('the score follows the rank of the character', () {
      WritingResult result(List<String> candidates, {int written = 2}) =>
          WritingResult(
            check: StrokeCheck(character, const []),
            character: character,
            candidates: candidates,
            written: written,
          );
      expect(result(['杯', '林']).score, 100);
      expect(result(['林', '杯']).score, 70);
      expect(result(['林']).score, 0);
      expect(result([]).status, 'fail');
      expect(result(['杯']).feedback, isNot(contains('strokes')));
      expect(
        result(['杯'], written: 3).feedback,
        contains('You wrote 3 strokes, it has 2.'),
      );
    });

    test('tips lower the score of a character that can be read', () {
      const down = [Offset(0.5, 0.1), Offset(0.5, 0.78)];
      const across = [Offset(0.1, 0.42), Offset(0.88, 0.42)];
      WritingResult result(List<List<Offset>> ink) => WritingResult(
        check: StrokeCheck(character, ink),
        character: character,
        candidates: ['杯'],
        written: 2,
      );
      expect(result([across, down]).status, 'good');
      final swapped = result([down, across]);
      expect((swapped.score, swapped.status), (90, 'warn'));
      expect(swapped.feedback, contains('• Order: write stroke 1 before'));
      expect(swapped.toJson()['tips'], hasLength(1));
    });
  });
}
