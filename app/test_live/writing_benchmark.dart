// How often does the stroke check blame good writing, and how many mistakes
// does it find? Needs a file with written characters (docs/report-notes.md says
// where they come from), so it is not part of the normal tests:
//
// The file is a JSON list of {"han", "medians", "groups", "ink"}: the first three
// as in ai-server/lessons, "ink" the written strokes as lists of [x, y] up to 1000.
//
//     flutter test test_live/writing_benchmark.dart --dart-define=INK=bench.json
import 'dart:convert';
import 'dart:io';
import 'dart:math';
import 'dart:ui';

import 'package:flutter_test/flutter_test.dart';
import 'package:hanziday/models/lesson.dart';
import 'package:hanziday/services/stroke_check.dart';

typedef Ink = List<List<Offset>>;

void main() {
  test('benchmark', () {
    final rows = (jsonDecode(
      File(const String.fromEnvironment('INK')).readAsStringSync(),
    ) as List).cast<Map<String, dynamic>>();
    final random = Random(1);
    final blamed = <String, int>{};
    final found = <String, (int, int)>{};
    var (characters, clean, otherCount) = (0, 0, 0);

    for (final row in rows) {
      final character = CharacterInfo.fromJson({
        ...row,
        'pinyin': '',
        'meaning': '',
        'radical': '',
        'origin': '',
        'strokes': const <String>[],
      });
      final Ink ink = [
        for (final stroke in row['ink'] as List)
          [
            for (final [x as num, y as num] in (stroke as List).cast<List>())
              Offset(x / 1000, y / 1000),
          ],
      ];
      // The person wrote another form of the character.
      if (ink.length != character.medians.length) {
        otherCount++;
        continue;
      }
      characters++;
      final check = StrokeCheck(character, ink);
      if (check.tips.isEmpty) clean++;
      for (final kind in {for (final t in check.tips) t.kind.name}) {
        blamed[kind] = (blamed[kind] ?? 0) + 1;
      }

      void mistake(String name, Ink wrong, bool Function(StrokeTip) right) {
        final (hits, all) = found[name] ?? (0, 0);
        final hit = StrokeCheck(character, wrong).tips.any(right);
        found[name] = (hits + (hit ? 1 : 0), all + 1);
      }

      // The written strokes may be in another order than the model.
      if (check.matches.contains(null)) continue;
      final i = random.nextInt(ink.length);
      final j = check.matches[i]!;
      Ink changed(Set<int> which, Offset Function(Offset) change) => [
        for (final (k, stroke) in ink.indexed)
          which.contains(k) ? stroke.map(change).toList() : stroke,
      ];
      Rect box(Set<int> which) {
        final points = [for (final k in which) ...ink[k]];
        return Rect.fromLTRB(
          points.map((p) => p.dx).reduce(min),
          points.map((p) => p.dy).reduce(min),
          points.map((p) => p.dx).reduce(max),
          points.map((p) => p.dy).reduce(max),
        );
      }

      bool about(StrokeTip tip) => tip.strokes.contains(j);
      final middle = box({i}).center;
      if (ink.length > 2) {
        if (i + 1 < ink.length && !blamedOrder(check)) {
          mistake('order: two neighbours swapped', [
            ...ink.take(i),
            ink[i + 1],
            ink[i],
            ...ink.skip(i + 2),
          ], (t) => t.kind == TipKind.order);
        }
        mistake(
          'a stroke is missing',
          [...ink]..removeAt(i),
          (t) => t.kind == TipKind.missing && about(t),
        );
        if (box({i}).longestSide > 0.25) {
          mistake('a stroke goes the other way', [
            for (final (k, s) in ink.indexed) k == i ? s.reversed.toList() : s,
          ], (t) => t.kind == TipKind.direction && about(t));
          for (final scale in [0.5, 2.0]) {
            mistake(
              'a stroke $scale times as long',
              changed({i}, (p) => middle + (p - middle) * scale),
              (t) => about(t) && t.text.contains(scale > 1 ? 'long' : 'short'),
            );
          }
        }
        for (final far in [0.15, 0.25]) {
          final way = Offset.fromDirection(random.nextDouble() * 2 * pi, far);
          mistake(
            'a stroke $far too far away',
            changed({i}, (p) => p + way),
            (t) => about(t) && t.kind == TipKind.stroke,
          );
        }
      }
      if (character.groups case [final a, final b] when b.place != 'inner') {
        final first = {
          for (final (k, m) in check.matches.indexed)
            if (a.strokes.contains(m)) k,
        };
        final side = b.place == 'right';
        for (final far in [0.15, 0.25]) {
          for (final (name, sign) in [('apart', -1), ('together', 1)]) {
            final way = side ? Offset(sign * far, 0) : Offset(0, sign * far);
            mistake(
              'parts $far too ${sign < 0 ? 'far apart' : 'close together'}',
              changed(first, (p) => p + way),
              (t) => t.kind == TipKind.part && t.text.contains(name),
            );
          }
        }
        // Around its inner edge, so the gap stays the same.
        final rect = box(first);
        final edge = side ? rect.centerRight : rect.bottomCenter;
        for (final scale in [0.6, 1.6]) {
          mistake(
            'a part $scale times as big',
            changed(first, (p) => edge + (p - edge) * scale),
            (t) => t.kind == TipKind.part && !t.text.contains(' and '),
          );
        }
      }
    }
    String part(int n, int all) => '$n/$all (${(100 * n / all).round()}%)';
    // ignore: avoid_print
    print(
      [
        '$characters characters, $otherCount with another number of strokes',
        'no tip at all: ${part(clean, characters)}',
        for (final e in blamed.entries)
          '  blamed for ${e.key}: ${part(e.value, characters)}',
        'mistakes found:',
        for (final e in found.entries)
          '  ${e.key}: ${part(e.value.$1, e.value.$2)}',
      ].join('\n'),
    );
  });
}

bool blamedOrder(StrokeCheck check) =>
    check.tips.any((tip) => tip.kind == TipKind.order);
