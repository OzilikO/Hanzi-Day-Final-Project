import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hanziday/services/lips.dart';
import 'package:hanziday/ui/lip_mirror.dart';
import 'package:material_ui/material_ui.dart';

import 'fakes.dart';

/// The 42 points of LipFinder.kt: eyes 100 pixels apart, a mouth 50 wide and
/// open by 10, its left corner (in the camera picture) at (200, 300).
Float64List points({double scale = 1}) {
  final all = List.filled(42 * 3, 0.0);
  void put(int i, double x, double y) {
    all[3 * i] = x * scale;
    all[3 * i + 1] = y * scale;
  }

  for (var i = 0; i < 40; i++) {
    put(i, 225, 300);
  }
  put(0, 200, 300);
  put(10, 250, 300);
  put(25, 225, 308);
  put(35, 225, 298);
  put(40, 175, 200);
  put(41, 275, 200);
  return Float64List.fromList(all);
}

Lips lips(int taken, {double width = 0.5, double pucker = 0}) => Lips(
  taken: taken,
  outer: const [Offset(-0.2, 0), Offset(0, 0.1), Offset(0.2, 0)],
  inner: const [Offset(-0.1, 0), Offset(0, 0.05), Offset(0.1, 0)],
  pucker: pucker,
  width: width,
  gap: 0.1,
);

void main() {
  test('the numbers do not depend on the distance to the phone', () {
    for (final scale in [1.0, 2.5]) {
      final seen = MediaPipeLips.parse({
        't': 5,
        'taken': 1000,
        'pucker': 0.3,
        'points': points(scale: scale),
      })!;
      expect(seen.taken, 1000);
      expect(seen.pucker, 0.3);
      expect(seen.width, closeTo(0.5, 1e-9));
      expect(seen.gap, closeTo(0.1, 1e-9));
      // Like in a mirror: what is left in the picture is drawn on the right.
      expect(seen.outer.first.dx, closeTo(0.25, 1e-9));
    }
    expect(MediaPipeLips.parse({'t': 5, 'taken': 1000}), isNull);
  });

  test('the track has the recording and the resting mouth before it', () {
    final track = LipTrack();
    expect(track.toJson(0, 1000), isNull);
    for (var t = 0; t < 4000; t += 100) {
      track.add(lips(t, width: t < 3000 ? 0.6 : 0.5));
    }
    final sent = jsonDecode(track.toJson(3000, 3500)!) as Map;
    expect(sent['resting_width'], 0.6);
    final pictures = sent['pictures'] as List;
    expect(pictures, hasLength(6));
    expect(pictures[1], [0.1, 0, 0.5, 0.1]);
    expect(track.at(3000, 0.22)!.taken, 3200);

    track.add(lips(20000)); // old ones are forgotten
    expect(track.toJson(0, 5000), isNull);
  });

  testWidgets('say it with the lips', (tester) async {
    final app = TestApp(token: 'secret')
      ..servers.words = [FakeServers.word(2, '苹果', 'píngguǒ', 'apple')]
      ..servers.lipResults = [
        {'shape': 'round', 'ok': false, 'at': 0.5, 'tip': 'Push your lips.'},
      ];
    await app.start(tester, size: const Size(384, 832));
    await tapOn(tester, find.text('苹果'));
    await tapOn(tester, find.text('Say it'));
    expect(find.byType(LipMirror), findsNothing);
    await tapOn(tester, find.text('Check my lips too'));
    expect(find.text('Starting the camera…'), findsOneWidget);

    void look() =>
        app.lipCamera.pictures.add(lips(DateTime.now().millisecondsSinceEpoch));
    app.lipCamera.pictures.add(null);
    await tester.pump();
    expect(find.textContaining('sees your face'), findsOneWidget);
    look();
    await tester.pump();
    expect(find.textContaining('These are your lips'), findsOneWidget);

    await tapOn(tester, find.byTooltip('Record'));
    look();
    await tapOn(tester, find.byTooltip('Stop'));
    await tester.scrollUntilVisible(
      find.textContaining('Push your lips.'),
      100,
      scrollable: find.byType(Scrollable).last,
    );
    final sent = app.servers.last('/api/pronunciation').body;
    expect(sent, contains('name="lips"'));
    expect(sent, contains('resting_width'));
    // The mirror and the picture next to the tip.
    final drawn = find.byWidgetPredicate(
      (w) => w is CustomPaint && w.painter is LipPainter,
      skipOffstage: false,
    );
    expect(drawn, findsAtLeast(1));
  });

  testWidgets('without the camera the word can still be said', (tester) async {
    final app = TestApp(token: 'secret')
      ..servers.words = [FakeServers.word(2, '苹果', 'píngguǒ', 'apple')];
    await app.start(tester, size: const Size(384, 832));
    await tapOn(tester, find.text('苹果'));
    await tapOn(tester, find.text('Say it'));
    await tapOn(tester, find.text('Check my lips too'));
    app.lipCamera.pictures.addError(PlatformException(code: 'camera_denied'));
    await tester.pumpAndSettle();
    expect(
      find.textContaining('The lip check needs the camera.'),
      findsOneWidget,
    );
    await tapOn(tester, find.byTooltip('Record'));
    await tapOn(tester, find.byTooltip('Stop'));
    expect(
      app.servers.last('/api/pronunciation').body,
      isNot(contains('name="lips"')),
    );
    await tester.scrollUntilVisible(
      find.text('Your lips were not in the picture.'),
      100,
      scrollable: find.byType(Scrollable).last,
    );
  });
}
