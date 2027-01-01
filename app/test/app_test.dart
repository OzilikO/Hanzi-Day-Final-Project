import 'dart:convert';
import 'dart:io';
import 'dart:ui' show ImageByteFormat;

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hanziday/models/word.dart';
import 'package:hanziday/ui/capture.dart';
import 'package:hanziday/ui/strokes.dart';
import 'package:hanziday/ui/widgets.dart';
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';

final _png = base64Decode(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGA'
  'WjR9awAAAABJRU5ErkJggg==',
);

void main() {
  final cup = FakeServers.word(1, '杯子', 'bēizi', 'cup');
  final apple = FakeServers.word(
    2,
    '苹果',
    'píngguǒ',
    'apple',
    stage: 'learning',
  );

  testWidgets('sign up opens the home screen', (tester) async {
    final app = TestApp();
    await app.start(tester);
    await tapOn(tester, find.text('Start learning'));
    expect(find.text('At least 3 characters'), findsOneWidget);
    expect(app.servers.requests, isEmpty);

    await tester.enterText(
      find.widgetWithText(TextFormField, 'User name'),
      'ozan',
    );
    await tester.enterText(
      find.widgetWithText(TextFormField, 'Password'),
      'a-good-password',
    );
    await tapOn(tester, find.bySemanticsLabel('Avatar tiger'));
    await tapOn(tester, find.text('Start learning'));

    final sent = jsonDecode(app.servers.last('/api/auth/signup').body) as Map;
    expect(sent['username'], 'ozan');
    expect(sent['avatar'], 'tiger');
    expect(find.text('Hello, Ozan!'), findsOneWidget);
  });

  testWidgets('every tab fits on a small phone', (tester) async {
    final app = TestApp(token: 'secret')..servers.words = [cup, apple];
    await app.start(tester);
    expect(find.text('2 words to review'), findsOneWidget);
    expect(find.text('Today’s goal: 2 of 5 words practised'), findsOneWidget);

    await tester.tap(find.text('Words'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'pingguo');
    await tester.pumpAndSettle();
    expect(find.text('苹果'), findsOneWidget);
    expect(find.text('杯子'), findsNothing);

    await tester.tap(find.text('Progress'));
    await tester.pumpAndSettle();
    expect(find.text('78%'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('kitchen · 4'), 100);
  });

  testWidgets('a new learner is invited to capture a word', (tester) async {
    final app = TestApp(token: 'secret');
    await app.start(tester);
    expect(find.text('All words reviewed'), findsOneWidget);
    await tester.tap(find.text('Words'));
    await tester.pumpAndSettle();
    expect(find.text('No words yet'), findsOneWidget);
    await tester.tap(find.text('Capture a word'));
    await tester.pumpAndSettle();
    expect(find.text('Take a photo'), findsOneWidget);
  });

  testWidgets('a photo shows the word and the other guesses', (tester) async {
    final app = TestApp(token: 'secret');
    app.servers.guesses = [
      {'han': '杯子', 'py': 'bēizi', 'en': 'cup', 'label': 'cup', 'score': 0.81},
      {'han': '碗', 'py': 'wǎn', 'en': 'bowl', 'label': 'bowl', 'score': 0.4},
    ];
    await app.start(tester);
    tester
        .state<NavigatorState>(find.byType(Navigator).first)
        .push(
          MaterialPageRoute<void>(
            builder: (_) => ResultPage(photo: Uint8List.fromList(_png)),
          ),
        );
    await tester.pumpAndSettle();
    // This phone has no model, so the server finds the words.
    expect(find.textContaining('the AI server is 81% sure'), findsOneWidget);
    await tapOn(tester, find.text('wǎn · bowl'));
    expect(find.textContaining('the AI server is 40% sure'), findsOneWidget);
  });

  testWidgets('the phone finds the word without the server', (tester) async {
    final app = TestApp(token: 'secret');
    app.photoModel.answer = const [
      Guess(han: '杯子', pinyin: 'bēizi', english: 'cup', score: 0.9),
    ];
    await app.start(tester);
    tester
        .state<NavigatorState>(find.byType(Navigator).first)
        .push(
          MaterialPageRoute<void>(
            builder: (_) => ResultPage(photo: Uint8List.fromList(_png)),
          ),
        );
    await tester.pumpAndSettle();
    expect(find.textContaining('your phone is 90% sure'), findsOneWidget);
    expect(app.servers.log, isNot(contains('POST /api/recognize')));
  });

  testWidgets('the Chinese word follows the English one', (tester) async {
    final app = TestApp(token: 'secret')
      ..servers.translations = {'turtle': '乌龟', 'lizard': '蜥蜴'};
    await app.start(tester, size: const Size(384, 832));
    tester
        .state<NavigatorState>(find.byType(Navigator).first)
        .push(
          MaterialPageRoute<void>(
            builder: (_) => ResultPage(photo: Uint8List.fromList(_png)),
          ),
        );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Type the word'));
    await tester.pumpAndSettle();
    final han = find.byType(TextFormField).first;
    final english = find.byType(TextFormField).last;
    String shown() => tester.widget<TextFormField>(han).controller!.text;
    Future<void> type(Finder field, String text) async {
      await tester.enterText(field, text);
      await tester.pump(const Duration(seconds: 1));
      await tester.pumpAndSettle();
    }

    await type(english, 'turtle');
    expect(shown(), '乌龟');
    await type(english, 'lizard');
    expect(shown(), '蜥蜴');
    await type(english, 'xyz');
    expect(find.text('No translation found.'), findsOneWidget);

    // What the learner typed in Chinese stays.
    await type(han, '龟');
    await type(english, 'turtle');
    expect(shown(), '龟');
    await type(han, '');
    await type(english, 'a turtle');
    expect(shown(), '');
    await type(english, 'turtle');
    expect(shown(), '乌龟');
  });

  testWidgets('a photo keeps its shape', (tester) async {
    for (final (width, height) in const [(300, 400), (400, 300), (100, 900)]) {
      final image = await tester.runAsync(
        () => createTestImage(width: width * 4, height: height * 4),
      );
      final png = await tester.runAsync(
        () => image!.toByteData(format: ImageByteFormat.png),
      );
      final photo = MemoryImage(png!.buffer.asUint8List());
      await tester.pumpWidget(
        MaterialApp(
          home: ListView(children: [WholePhoto(photo, label: 'photo')]),
        ),
      );
      await tester.runAsync(
        () => precacheImage(photo, tester.element(find.byType(WholePhoto))),
      );
      await tester.pumpAndSettle();
      final size = tester.getSize(find.byType(RawImage));
      expect(size.aspectRatio, closeTo(width / height, 0.01));
      expect(size.height, lessThanOrEqualTo(600 * 0.45));
    }
  });

  testWidgets('pages end above the navigation bar', (tester) async {
    final app = TestApp(token: 'secret')..servers.words = [cup];
    await app.start(tester, bars: (top: 30, bottom: 48));
    await tapOn(tester, find.text('杯子'));
    await tester.drag(find.byType(ListView).last, const Offset(0, -5000));
    await tester.pumpAndSettle();
    final last = find.text('Radical 木 · 2 strokes').last;
    expect(tester.getRect(last).bottom, lessThan(640 - 48));
  });

  testWidgets('the lesson teaches use and characters', (tester) async {
    final app = TestApp(token: 'secret')..servers.words = [cup];
    await app.start(tester);
    await tapOn(tester, find.text('杯子'));
    expect(find.text('Say it'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('一个杯子'), 100);
    await tester.scrollUntilVisible(find.text('My cup is white.'), 100);
    await tester.scrollUntilVisible(find.text('meaning of 子'), 100);
    expect(find.text('Radical 木 · 2 strokes'), findsWidgets);
  });

  testWidgets('say it: record, feedback, result is kept', (tester) async {
    final app = TestApp(token: 'secret')..servers.words = [apple];
    await app.start(tester);
    await tapOn(tester, find.text('苹果'));
    await tapOn(tester, find.text('Say it'));
    await tapOn(tester, find.byTooltip('Record'));
    expect(find.text('Listening… tap to stop'), findsOneWidget);
    await tapOn(tester, find.byTooltip('Stop'));
    await tester.scrollUntilVisible(
      find.textContaining('tone 3 too flat.'),
      100,
      scrollable: find.byType(Scrollable).last,
    );
    final kept =
        jsonDecode(app.servers.last('/api/words/2/practices').body) as Map;
    expect(kept['kind'], 'pronunciation');
    expect(kept['score'], 78);
    expect(kept['details'], hasLength(2));
  });

  testWidgets('say it without the microphone permission', (tester) async {
    final app = TestApp(token: 'secret')..servers.words = [apple];
    app.voice.allowed = false;
    await app.start(tester);
    await tapOn(tester, find.text('苹果'));
    await tapOn(tester, find.text('Say it'));
    await tapOn(tester, find.byTooltip('Record'));
    expect(find.textContaining('Allow the microphone'), findsOneWidget);
  });

  testWidgets('write it: strokes go to the model', (tester) async {
    final app = TestApp(token: 'secret')..servers.words = [cup];
    await app.start(tester, size: const Size(400, 860));
    await tapOn(tester, find.text('杯子'));
    await tapOn(tester, find.text('Write it'));

    Future<void> write(String han) async {
      final area = find.bySemanticsLabel('Writing area for $han');
      final box = tester.getRect(area);
      await tester.dragFrom(
        box.centerLeft + const Offset(40, 0),
        const Offset(200, 0),
      );
      await tester.dragFrom(
        box.topCenter + const Offset(0, 40),
        const Offset(0, 200),
      );
      await tester.pumpAndSettle();
      expect(find.text('Stroke 2 of 2'), findsOneWidget);
      await tapOn(tester, find.text('Check'));
    }

    app.handwriting.answer = ['杯'];
    await write('杯');
    expect(app.handwriting.strokes, hasLength(2));
    expect(find.textContaining('The model reads it as 杯.'), findsOneWidget);
    await tapOn(tester, find.text('Next character'));

    app.handwriting.answer = ['了', '子'];
    await write('子');
    await tapOn(tester, find.text('Finish'));
    final kept =
        jsonDecode(app.servers.last('/api/words/1/practices').body) as Map;
    expect((kept['kind'], kept['score']), ('writing', 85));
    expect(find.text('Write it'), findsOneWidget); // back on the lesson
  });

  group('the writing page', () {
    Future<TestApp> open(WidgetTester tester) async {
      final app = TestApp(token: 'secret')..servers.words = [cup];
      // A Galaxy S23 FE.
      await app.start(tester, size: const Size(384, 832));
      await tapOn(tester, find.text('杯子'));
      await tapOn(tester, find.text('Write it'));
      return app;
    }

    Finder paper() => find.bySemanticsLabel('Writing area for 杯');
    StrokePainter painter(WidgetTester tester, Finder area) =>
        tester
                .widgetList<CustomPaint>(
                  find.descendant(
                    of: area,
                    matching: find.byType(CustomPaint),
                    matchRoot: true,
                  ),
                )
                .first
                .painter!
            as StrokePainter;

    testWidgets('a hint shows one stroke, the trace all', (tester) async {
      await open(tester);
      StrokePainter now() => painter(tester, paper());
      expect((now().guide, now().highlight), (true, null));
      await tapOn(tester, find.text('Hide trace'));
      expect((now().guide, now().highlight), (false, null));
      await tapOn(tester, find.text('Hint'));
      expect((now().guide, now().highlight), (false, 0));

      // The hint stays while its stroke is written, the next one is not shown.
      final box = tester.getRect(paper());
      final finger = await tester.startGesture(
        box.centerLeft + const Offset(40, 0),
      );
      await finger.moveBy(const Offset(200, 0));
      await tester.pump();
      expect(now().highlight, 0);
      await finger.up();
      await tester.pump();
      expect(now().highlight, null);

      await tapOn(tester, find.text('Hint'));
      expect(now().highlight, 1);
      await tapOn(tester, find.byTooltip('Undo'));
      expect((now().highlight, now().ink.length), (null, 0));
      await tapOn(tester, find.text('Show trace'));
      expect(now().guide, true);
    });

    testWidgets('a photo of writing on paper', (tester) async {
      final app = await open(tester);
      final file = File('test/data/air_writing.json').absolute.path;
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
        const MethodChannel('plugins.flutter.io/image_picker'),
        (call) async => file, // any file: the server is not real
      );
      await tapOn(tester, find.text('Photo'));
      expect(find.bySemanticsLabel('How 杯 is written'), findsOneWidget);
      await tapOn(tester, find.text('Hint'));
      await tapOn(tester, find.text('Hint'));
      final sheet = find.bySemanticsLabel('How 杯 is written');
      expect(painter(tester, sheet).highlight, 1);

      Future<void> photograph() async {
        await tester.ensureVisible(find.text('Take a photo'));
        await tester.runAsync(() async {
          await tester.tap(find.text('Take a photo'));
          await Future<void>.delayed(const Duration(milliseconds: 200));
        });
        await tester.pumpAndSettle();
      }

      await photograph(); // an empty sheet
      expect(find.textContaining('see any writing'), findsOneWidget);

      app.servers.handwriting = {
        'candidates': ['林', '杯'],
        'strokes': [
          [
            [0.1, 0.42],
            [0.9, 0.42],
          ],
          null,
        ],
        'extra': <Object>[],
        'picture': base64Encode(_png),
      };
      await photograph();
      expect(app.servers.last('/api/handwriting').body, contains('name="han"'));
      expect(find.textContaining('it looks more like 林.'), findsOneWidget);
      expect(find.textContaining('Stroke 2 is missing'), findsOneWidget);
      expect(find.bySemanticsLabel('Your writing of 杯'), findsOneWidget);

      await tapOn(tester, find.text('Try again'));
      expect(find.text('Take a photo'), findsOneWidget);
    });
  });

  testWidgets('review: a forgotten word comes back', (tester) async {
    final app = TestApp(token: 'secret')..servers.words = [cup, apple];
    await app.start(tester);
    await tapOn(tester, find.text('Start'));
    expect(find.text('杯子'), findsOneWidget);
    expect(find.text('cup'), findsNothing); // hidden until asked

    Future<void> rate(String button) async {
      await tapOn(tester, find.text('Show the answer'));
      await tapOn(tester, find.text(button));
    }

    await tapOn(tester, find.text('Show the answer'));
    expect(find.text('8 days'), findsOneWidget);
    await tapOn(tester, find.text('Again'));
    await rate('Good'); // apple
    expect(find.text('杯子'), findsOneWidget); // again
    await rate('Easy');
    expect(find.text('You reviewed 2 words.'), findsOneWidget);
    expect(app.servers.log.where((l) => l.endsWith('/review')), [
      'POST /api/words/1/review',
      'POST /api/words/2/review',
      'POST /api/words/1/review',
    ]);
  });

  testWidgets('tutor: the plan opens the right screens', (tester) async {
    Map<String, dynamic> step(String kind, [String word = '']) => {
      'kind': kind,
      'word': word,
      'pinyin': 'bēizi',
      'english': 'cup',
      'reason': 'Because of $kind.',
    };
    final app = TestApp(token: 'secret')..servers.words = [cup];
    app.servers.steps = [step('review'), step('speak', '杯子')];
    await app.start(tester);

    final sent = jsonDecode(app.servers.last('/api/tutor/plan').body) as Map;
    final learner = sent['learner'] as Map;
    expect((learner['words'] as List).single['han'], '杯子');
    expect(learner['hardest'], ['杯子']);
    expect(jsonEncode(sent), isNot(contains('Ozan'))); // no name

    await tapOn(tester, find.text('Say 杯子'));
    expect(find.byTooltip('Record'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    await tapOn(tester, find.text('Review your words'));
    expect(find.text('Show the answer'), findsOneWidget);
  });

  testWidgets('tutor: finished steps disappear', (tester) async {
    Map<String, dynamic> step(String kind, String word) => {
      'kind': kind,
      'word': word,
      'pinyin': '',
      'english': '',
      'reason': 'Because.',
    };
    final app = TestApp(token: 'secret')
      ..servers.words = [
        {...cup, 'due': '2100-01-01T10:00:00+03:00'},
      ];
    app.servers.steps = [
      step('review', ''), // nothing is due
      step('find', '杯子'), // already in the notebook
      step('write', '书'), // deleted meanwhile
    ];
    await app.start(tester);
    expect(find.text('Review your words'), findsNothing);
    expect(find.text('Find 杯子'), findsNothing);
    expect(find.text('Write 书'), findsNothing);

    app.servers.steps = [step('speak', '杯子')];
    await tapOn(tester, find.text('All done! Plan the next lesson'));
    expect(find.text('Say 杯子'), findsOneWidget);
  });

  testWidgets('tutor: ask a question', (tester) async {
    final app = TestApp(token: 'secret')..servers.words = [cup];
    await app.start(tester);
    await tapOn(tester, find.text('Ask the tutor'));

    // When it fails, the question is not lost.
    app.servers.tutorStatus = 503;
    await tester.enterText(find.byType(TextField), 'What is hello?');
    await tester.tap(find.byTooltip('Send'));
    await tester.pumpAndSettle();
    expect(find.textContaining('The tutor chat is off.'), findsOneWidget);
    expect(find.text('What is hello?'), findsOneWidget);

    app.servers.tutorStatus = 200;
    await tester.tap(find.byTooltip('Send'));
    await tester.pumpAndSettle();
    expect(find.text('你好 (nǐ hǎo) means hello.'), findsOneWidget);
    final sent = jsonDecode(app.servers.last('/api/tutor/chat').body) as Map;
    expect(sent['messages'], [
      {'role': 'user', 'content': 'What is hello?'},
    ]);
  });

  testWidgets('profile: change it, then log out', (tester) async {
    final app = TestApp(token: 'secret');
    await app.start(tester);
    await tapOn(tester, find.byTooltip('Profile'));
    await tester.enterText(find.byType(TextField), '小明');
    await tapOn(tester, find.text('Save'));
    expect(find.text('Hello, 小明!'), findsOneWidget);

    await tapOn(tester, find.byTooltip('Profile'));
    await tapOn(tester, find.text('Log out'));
    expect(find.text('Sign up'), findsOneWidget);
    expect(app.store.token, isNull);
  });

  testWidgets('offline: explains and lets the address be changed', (
    tester,
  ) async {
    final app = TestApp(token: 'secret')..servers.offline = true;
    await app.start(tester);
    expect(find.text('Your words were not loaded'), findsOneWidget);
    await tapOn(tester, find.text('Server addresses'));
    app.servers.offline = false;
    await tester.enterText(
      find.widgetWithText(TextFormField, 'Cloud server'),
      'cloud',
    );
    await tester.tap(find.text('Save'));
    await tester.pumpAndSettle();
    expect(app.store.servers.cloud, 'http://cloud');
    expect(find.text('Hello, Ozan!'), findsOneWidget);
  });
}
