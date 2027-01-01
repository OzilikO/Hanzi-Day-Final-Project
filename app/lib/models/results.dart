import 'dart:convert';
import 'dart:typed_data';
import 'dart:ui';

/// The pronunciation check of one recording (POST /api/pronunciation).
class PronunciationResult {
  const PronunciationResult({
    required this.score,
    required this.status,
    required this.heard,
    required this.syllables,
  });

  final int score;
  final String status; // good, warn, fail
  final String heard;
  final List<SyllableResult> syllables;

  factory PronunciationResult.fromJson(Map<String, dynamic> json) =>
      PronunciationResult(
        score: json['overall_score'] as int,
        status: json['status'] as String,
        heard: json['heard'] as String? ?? '',
        syllables: [
          for (final s in json['syllables'] as List)
            SyllableResult(
              han: s['han'] as String,
              pinyin: s['pinyin'] as String,
              score: s['score'] as int,
              status: s['status'] as String,
              feedback: s['feedback'] as String? ?? '',
              lips: [
                for (final lips in s['lips'] as List? ?? const [])
                  LipResult.fromJson(lips as Map<String, dynamic>),
              ],
            ),
        ],
      );
}

class SyllableResult {
  const SyllableResult({
    required this.han,
    required this.pinyin,
    required this.score,
    required this.status,
    required this.feedback,
    this.lips = const [],
  });

  final String han;
  final String pinyin;
  final int score;
  final String status;
  final String feedback;
  final List<LipResult> lips; // empty: no special shape, or not checked

  Map<String, dynamic> toJson() => {
    'han': han,
    'pinyin': pinyin,
    'score': score,
    'status': status,
    'feedback': feedback,
  };
}

/// What the lips did for one sound: a hint next to the score.
class LipResult {
  const LipResult({required this.ok, required this.at, required this.tip});

  final bool? ok; // null: the lips were not in the picture
  final double? at; // seconds: when the shape was clearest
  final String tip;

  factory LipResult.fromJson(Map<String, dynamic> json) => LipResult(
    ok: json['ok'] as bool?,
    at: (json['at'] as num?)?.toDouble(),
    tip: json['tip'] as String,
  );
}

/// The numbers of the Today and Progress tabs (GET /api/progress).
class Progress {
  const Progress({
    required this.totalWords,
    required this.stages,
    required this.due,
    required this.streak,
    required this.practisedToday,
    required this.week,
    required this.writingAverage,
    required this.pronunciationAverage,
    required this.hardest,
    required this.interests,
  });

  final int totalWords;
  final Map<String, int> stages;
  final int due;
  final int streak;
  final int practisedToday;
  final List<(DateTime, int)> week; // new words per day, today last
  final int? writingAverage;
  final int? pronunciationAverage;
  final List<int> hardest; // word ids
  final List<(String, int)> interests; // most photographed object groups

  factory Progress.fromJson(Map<String, dynamic> json) {
    final averages = json['averages'] as Map;
    return Progress(
      totalWords: json['total_words'] as int,
      stages: Map<String, int>.from(json['stages'] as Map),
      due: json['due'] as int,
      streak: json['streak'] as int,
      practisedToday: json['practised_today'] as int,
      week: [
        for (final d in json['week'] as List)
          (DateTime.parse(d['date'] as String), d['words'] as int),
      ],
      writingAverage: averages['writing'] as int?,
      pronunciationAverage: averages['pronunciation'] as int?,
      hardest: List<int>.from(json['hardest'] as List),
      interests: [
        for (final i in json['interests'] as List)
          (i['category'] as String, i['count'] as int),
      ],
    );
  }
}

/// A character written on paper (POST /api/handwriting). All points are in the
/// writing square, from (0, 0) at the top left to (1, 1).
class WritingPhoto {
  const WritingPhoto({
    required this.candidates,
    required this.strokes,
    required this.extra,
    required this.picture,
  });

  final List<String> candidates; // what the model reads, best first

  /// For every stroke of the character its line on the paper, null: missing.
  /// Empty: the strokes can't be told apart, or are not known.
  final List<List<Offset>?> strokes;
  final List<List<Offset>> extra; // lines that belong to no stroke
  final Uint8List picture; // the ink alone, as a PNG of the writing square

  factory WritingPhoto.fromJson(Map<String, dynamic> json) {
    List<Offset> line(Object? points) => [
      for (final [x as num, y as num] in (points! as List).cast<List>())
        Offset(x.toDouble(), y.toDouble()),
    ];
    return WritingPhoto(
      candidates: (json['candidates'] as List).cast(),
      strokes: [
        for (final stroke in json['strokes'] as List)
          stroke == null ? null : line(stroke),
      ],
      extra: [for (final stroke in json['extra'] as List) line(stroke)],
      picture: base64Decode(json['picture'] as String),
    );
  }
}
