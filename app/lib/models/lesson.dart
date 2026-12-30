/// What the AI server teaches about a word (GET /api/lesson).
class Lesson {
  const Lesson({
    required this.word,
    required this.characters,
    this.measure,
    this.example,
  });

  final String word;
  final List<CharacterInfo> characters;
  final Phrase? measure; // 一个杯子
  final Phrase? example;

  factory Lesson.fromJson(Map<String, dynamic> json) => Lesson(
    word: json['word'] as String,
    characters: [
      for (final c in json['characters'] as List)
        CharacterInfo.fromJson(c as Map<String, dynamic>),
    ],
    measure: Phrase.maybe(json['measure']),
    example: Phrase.maybe(json['example']),
  );
}

class Phrase {
  const Phrase(this.han, this.pinyin, this.english);

  final String han;
  final String pinyin;
  final String english;

  static Phrase? maybe(Object? json) => json is Map
      ? Phrase(
          json['han'] as String,
          json['pinyin'] as String,
          json['english'] as String? ?? '',
        )
      : null;
}

class CharacterInfo {
  const CharacterInfo({
    required this.han,
    required this.pinyin,
    this.meaning = '',
    this.radical = '',
    this.origin = '',
    this.strokes = const [],
    this.medians = const [],
  });

  final String han;
  final String pinyin;
  final String meaning;
  final String radical;
  final String origin;

  /// Outline of each stroke as an SVG path, in writing order.
  final List<String> strokes;

  /// The line through the middle of each stroke: where the pen moves.
  final List<List<(double, double)>> medians;

  factory CharacterInfo.fromJson(Map<String, dynamic> json) => CharacterInfo(
    han: json['han'] as String,
    pinyin: json['pinyin'] as String,
    meaning: json['meaning'] as String,
    radical: json['radical'] as String,
    origin: json['origin'] as String,
    strokes: List<String>.from(json['strokes'] as List),
    medians: [
      for (final median in json['medians'] as List)
        [
          for (final p in median as List)
            ((p[0] as num).toDouble(), (p[1] as num).toDouble()),
        ],
    ],
  );
}
