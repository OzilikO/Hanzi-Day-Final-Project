import 'dart:convert';
import 'dart:io';
import 'dart:math';
import 'dart:typed_data';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hanziday/models/lesson.dart';
import 'package:hanziday/services/air_pen.dart';
import 'package:hanziday/services/hands.dart';
import 'package:hanziday/ui/writing_page.dart';
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';

/// A hand whose points are all at one place.
Hand hand(double x, double y, [String gesture = 'Pointing_Up']) =>
    Hand(points: List.filled(21, Offset(x, y)), gesture: gesture, reach: 0.55);

/// Right hand at [x], left hand open or closed; null: not in the picture.
HandsPicture picture(int t, double? x, {bool? closed}) => (
  t: t,
  hands: [
    if (x != null) hand(x, 0.3),
    if (closed != null) hand(0.1, 0.8, closed ? 'Closed_Fist' : 'Open_Palm'),
  ],
);

void main() {
  group('pen', () {
    test('the other hand presses and lifts it', () {
      final pen = AirPen();
      final moves = [
        pen.update(picture(0, 0.6, closed: false)),
        pen.update(picture(40, 0.6, closed: true)), // one picture is not sure
        pen.update(picture(80, 0.6, closed: true)),
        pen.update(picture(120, 0.65, closed: true)),
        pen.update(picture(160, 0.7, closed: false)),
        pen.update(picture(200, 0.7, closed: false)),
      ];
      expect(moves, [
        PenMove.none,
        PenMove.none,
        PenMove.start,
        PenMove.draw,
        PenMove.draw,
        PenMove.none,
      ]);
    });

    test('a short gap does not break the stroke, a long one does', () {
      final pen = AirPen();
      for (final t in [0, 40, 80]) {
        pen.update(picture(t, 0.6, closed: true));
      }
      expect(pen.down, isTrue);
      expect(pen.update(picture(120, null, closed: true)), PenMove.none);
      expect(pen.update(picture(160, 0.62, closed: true)), PenMove.draw);
      expect(pen.update(picture(200, 0.62)), PenMove.draw); // button hidden
      // The model often loses a closed hand that it sees from the side.
      expect(pen.update(picture(1600, 0.62)), PenMove.draw);
      expect(pen.update(picture(1800, 0.62)), PenMove.none);
      expect(pen.down, isFalse);
    });

    test('an open hand lifts the pen after a closed one was lost', () {
      final pen = AirPen();
      for (final t in [0, 40, 80]) {
        pen.update(picture(t, 0.6, closed: true));
      }
      pen
        ..update(picture(600, 0.6))
        ..update(picture(640, 0.6, closed: false))
        ..update(picture(680, 0.6, closed: false));
      expect(pen.down, isFalse);
    });

    test('at an angle the fingers decide', () {
      bool? closed(double reach, [String gesture = 'None']) =>
          Hand(points: const [], gesture: gesture, reach: reach).closed;
      expect(closed(0.45), isTrue);
      expect(closed(0.55), isNull);
      expect(closed(0.65), isFalse);
      expect(closed(0.65, 'Closed_Fist'), isTrue);

      // A palm of 10 cm, all finger tips 4 cm in front of their knuckles.
      final world = List.filled(63, 0.0);
      for (final knuckle in [5, 9, 13, 17]) {
        world[3 * knuckle + 1] = world[3 * (knuckle + 3) + 1] = 0.1;
        world[3 * (knuckle + 3) + 2] = 0.04;
      }
      final hand = Hand.fromCamera(List.filled(42, 0), world, 'None');
      expect(hand.reach, closeTo(0.4, 1e-9));
    });

    test('hands keep their roles when they come close', () {
      final pen = AirPen();
      for (var i = 0; i <= 10; i++) {
        // The writing hand moves far to the left, above the other one.
        pen.update(picture(40 * i, 0.9 - 0.08 * i, closed: false));
      }
      expect(pen.writer!.gesture, 'Pointing_Up');
      expect(pen.button!.gesture, 'Open_Palm');
    });

    test('left-handed: the sides are swapped', () {
      final pen = AirPen(rightHanded: false)
        ..update(picture(0, 0.8, closed: false));
      expect(pen.writer!.points.first.dx, 0.1);
    });

    test('the smoothing calms a still hand and follows a moving one', () {
      final random = Random(1);
      final still = SmoothValue();
      final values = [
        for (var i = 0; i < 50; i++)
          still.next(0.5 + 0.01 * (random.nextDouble() - 0.5), 40 * i),
      ].skip(10);
      expect(values.reduce(max) - values.reduce(min), lessThan(0.006));

      final moving = SmoothValue();
      late double value;
      for (var i = 0; i < 25; i++) {
        value = moving.next(0.02 * i, 40 * i);
      }
      expect(value, closeTo(0.48, 0.03));
    });
  });

  // The film was made from photos of hands that follow the strokes of 人. What
  // is in the file is what MediaPipe's real model found in it.
  testWidgets('writes 人 in the air', (tester) async {
    final film = jsonDecode(
      File('test/data/air_writing.json').readAsStringSync(),
    ) as Map<String, dynamic>;
    final strokes = [
      for (final stroke in film['medians'] as List)
        [
          for (final [x as num, y as num] in (stroke as List).cast<List>())
            Offset(x / 1.024, (900 - y) / 1.024),
        ],
    ];
    final app = TestApp(token: 'secret')
      ..servers.words = [FakeServers.word(1, '人', 'rén', 'person')];
    // The screen of a Galaxy S23 FE, with its two bars.
    await app.start(
      tester,
      size: const Size(384, 832),
      bars: (top: 34, bottom: 48),
    );
    final lesson = Lesson.fromJson(FakeServers.lesson('人'));
    tester
        .state<NavigatorState>(find.byType(Navigator).first)
        .push(
          MaterialPageRoute<void>(
            builder: (_) => WritingPage(
              word: app.state.words.single,
              characters: lesson.characters,
            ),
          ),
        );
    await tester.pumpAndSettle();
    await tester.tap(find.text('In the air'));
    await tester.pump();
    expect(find.text('Starting the camera…'), findsOneWidget);

    Float64List numbers(Object? list) => Float64List.fromList([
      for (final n in list! as List) (n as num).toDouble(),
    ]);
    for (final p in film['pictures'] as List) {
      app.handCamera.pictures.add(
        MediaPipeHands.parse({
          't': p['t'],
          'hands': [
            for (final h in p['hands'] as List)
              {
                'points': numbers(h['points']),
                'world': numbers(h['world']),
                'gesture': h['gesture'],
              },
          ],
        }),
      );
      await tester.pump(const Duration(milliseconds: 40));
    }
    expect(find.text('Stroke 2 of 2'), findsOneWidget);

    app.handwriting.answer = ['人'];
    // Without scrolling: both hands are busy.
    expect(tester.getRect(find.text('Check')).bottom, lessThan(832 - 48));
    await tester.tap(find.text('Check'));
    await tester.pumpAndSettle();
    expect(find.textContaining('The model reads it as 人.'), findsOneWidget);

    final ink = app.handwriting.strokes;
    expect(ink, hasLength(2));
    for (final (i, stroke) in strokes.indexed) {
      final from = Offset(ink[i].first.x, ink[i].first.y);
      final to = Offset(ink[i].last.x, ink[i].last.y);
      expect((from - stroke.first).distance, lessThan(25)); // of 1000
      expect((to - stroke.last).distance, lessThan(25));
    }
  });

  testWidgets('without the camera it explains why', (tester) async {
    final app = TestApp(token: 'secret')
      ..servers.words = [FakeServers.word(1, '人', 'rén', 'person')];
    await app.start(tester, size: const Size(360, 780));
    tester
        .state<NavigatorState>(find.byType(Navigator).first)
        .push(
          MaterialPageRoute<void>(
            builder: (_) => WritingPage(
              word: app.state.words.single,
              characters: Lesson.fromJson(FakeServers.lesson('人')).characters,
            ),
          ),
        );
    await tester.pumpAndSettle();
    await tester.tap(find.text('In the air'));
    await tester.pump();
    app.handCamera.pictures.addError(PlatformException(code: 'camera_denied'));
    await tester.pump();
    expect(find.textContaining('needs the camera'), findsOneWidget);
    await tester.tap(find.text('On the screen'));
    await tester.pump();
    expect(find.bySemanticsLabel('Writing area for 人'), findsOneWidget);
  });
}
