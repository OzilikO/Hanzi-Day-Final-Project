import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:hanziday/models/lesson.dart';
import 'package:hanziday/services/stroke_check.dart';

typedef Ink = List<List<Offset>>;

final _data = jsonDecode(
  File('test/data/characters.json').readAsStringSync(),
) as Map<String, dynamic>;

CharacterInfo character(String han) => CharacterInfo.fromJson({
  ...(_data[han] as Map).cast<String, dynamic>(),
  'han': han,
  'pinyin': '',
  'meaning': '',
  'radical': '',
  'origin': '',
});

/// Written exactly like the model.
Ink perfect(CharacterInfo character) => [
  for (final median in character.medians)
    [for (final (x, y) in median) Offset(x / 1024, (900 - y) / 1024)],
];

Ink moved(Ink ink, Iterable<int> which, Offset Function(Offset) change) => [
  for (final (i, stroke) in ink.indexed)
    which.contains(i) ? stroke.map(change).toList() : stroke,
];

void main() {
  // 杯: 木 (strokes 1 to 4) on the left, 不 (5 to 8) on the right.
  final cup = character('杯');
  final good = perfect(cup);
  const left = [0, 1, 2, 3];

  List<String> tips(Ink ink, [CharacterInfo? of]) => [
    for (final tip in StrokeCheck(of ?? cup, ink).tips) tip.text,
  ];

  test('good writing gets no tip, also when it is smaller and elsewhere', () {
    expect(tips(good), isEmpty);
    final small = moved(good, [
      for (var i = 0; i < 8; i++) i,
    ], (p) => p * 0.7 + const Offset(0.2, 0.2));
    expect(tips(small), isEmpty);
  });

  test('wrong order', () {
    final wrong = [good[1], good[0], ...good.skip(2)];
    expect(tips(wrong), ['Order: write stroke 1 before stroke 2.']);
    expect(StrokeCheck(cup, wrong).matches.take(3), [1, 0, 2]);

    final water = character('水');
    final [hook, ...rest] = perfect(water);
    expect(tips([...rest, hook], water), [
      'Order: write stroke 1 before stroke 2.',
    ]);
  });

  test('wrong direction', () {
    final wrong = [good.first.reversed.toList(), ...good.skip(1)];
    expect(tips(wrong), ['Stroke 1 goes the other way: start at the left.']);
  });

  test('on paper: size and place, but no order and direction', () {
    List<String> onPaper(
      List<List<Offset>?> strokes, [
      List<List<Offset>> extra = const [],
    ]) => [
      for (final tip in StrokeCheck.onPaper(cup, strokes, extra: extra).tips)
        tip.text,
    ];
    expect(onPaper(good), isEmpty);
    expect(onPaper([...good]..[4] = null), [
      'Stroke 5 is missing or joined with another one. Lift the pen after '
          'every stroke.',
    ]);
    expect(onPaper(moved(good, left, (p) => p.translate(-0.15, 0))), [
      '木 (left) and 不 (right) are too far apart.',
    ]);
    expect(
      onPaper(good, [
        [const Offset(0.1, 0.9), const Offset(0.5, 0.95)],
      ]),
      ['One stroke does not belong to the character.'],
    );
    expect(onPaper([]), isEmpty); // can't be told apart
  });

  test('missing and extra strokes', () {
    expect(tips([...good]..removeAt(4)).first, startsWith('Stroke 5 is missi'));
    expect(
      tips([
        ...good,
        [const Offset(0.1, 0.9), const Offset(0.9, 0.9)],
      ]).first,
      'One stroke does not belong to the character.',
    );
  });

  test('parts: too far apart, too close, too big', () {
    Ink shifted(double x) => moved(good, left, (p) => p.translate(x, 0));
    expect(tips(shifted(-0.15)), ['木 (left) and 不 (right) are too far apart.']);
    expect(tips(shifted(0.15)), [
      '木 (left) and 不 (right) are too close together.',
    ]);
    final flat = moved(
      good,
      left,
      (p) => Offset(p.dx, 0.5 + 0.6 * (p.dy - 0.5)),
    );
    expect(tips(flat), ['木 (left) is too flat next to 不 (right).']);
  });

  test('one stroke too long or at the wrong place', () {
    final bar = good[4];
    final middle = Offset.lerp(bar.first, bar.last, 0.5)!;
    expect(
      tips(moved(good, [4], (p) => middle + (p - middle) * 0.4)),
      contains('Stroke 5 is too short.'),
    );
    expect(
      tips(moved(good, [7], (p) => p.translate(0, 0.2))),
      contains('Stroke 8 is too low.'),
    );
  });

  test('the whole character', () {
    const all = [0, 1, 2, 3, 4, 5, 6, 7];
    expect(tips(moved(good, all, (p) => p * 0.4)), [
      'Write bigger: fill the square.',
    ]);
    expect(tips(moved(good, all, (p) => p.translate(0.2, 0))), [
      'The whole character is too far right.',
    ]);
  });

  test('odd ink does not crash', () {
    const dot = [Offset(0.5, 0.5)];
    expect(tips([dot]), isNotEmpty);
    expect(tips([for (var i = 0; i < 20; i++) dot]), isNotEmpty);
    expect(tips([]), isEmpty);
    const unknown = CharacterInfo(han: '們', pinyin: 'men');
    expect(tips([dot], unknown), isEmpty);
  });

  test('assign finds the cheapest pairs', () {
    expect(
      assign([
        [4, 1, 3],
        [2, 0, 5],
        [3, 2, 2],
      ]),
      [1, 0, 2],
    );
  });
}
