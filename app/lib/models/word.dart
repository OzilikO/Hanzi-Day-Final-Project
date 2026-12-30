/// One answer of the recognition model for a photo, or a word typed by hand.
class Guess {
  const Guess({
    required this.han,
    required this.pinyin,
    required this.english,
    this.label = '',
    this.category = '',
    this.score,
  });

  final String han;
  final String pinyin;
  final String english;
  final String label; // what the model saw, in English
  final String category; // group of the object, e.g. "kitchen"
  final double? score; // 0-1, how sure the model is

  Guess withScore(double score) => Guess(
    han: han,
    pinyin: pinyin,
    english: english,
    label: label,
    category: category,
    score: score,
  );

  factory Guess.fromJson(Map<String, dynamic> json) => Guess(
    han: json['han'] as String,
    pinyin: json['py'] as String,
    english: json['en'] as String,
    label: json['label'] as String? ?? '',
    category: json['category'] as String? ?? '',
    score: (json['score'] as num?)?.toDouble(),
  );
}

/// A word in the learner's notebook, with its review state.
class SavedWord {
  const SavedWord({
    required this.id,
    required this.han,
    required this.pinyin,
    required this.english,
    required this.category,
    required this.hasPhoto,
    required this.stage,
    required this.strength,
    required this.due,
    required this.created,
    this.intervals = const {},
  });

  final int id;
  final String han;
  final String pinyin;
  final String english;
  final String category;
  final bool hasPhoto;
  final String stage; // new, learning, mastered
  final int strength; // chance to remember it now, percent
  final DateTime due;
  final DateTime created;

  /// Only in a review session: {"again": "1 min", ..., "easy": "8 days"}.
  final Map<String, String> intervals;

  factory SavedWord.fromJson(Map<String, dynamic> json) => SavedWord(
    id: json['id'] as int,
    han: json['han'] as String,
    pinyin: json['pinyin'] as String,
    english: json['english'] as String,
    category: json['category'] as String,
    hasPhoto: json['has_photo'] as bool,
    stage: json['stage'] as String,
    strength: json['strength'] as int,
    due: DateTime.parse(json['due'] as String),
    created: DateTime.parse(json['created'] as String),
    intervals: Map<String, String>.from(json['intervals'] as Map? ?? const {}),
  );

  /// Finds "bēizi" when the learner types "beizi", "杯" or "cup".
  bool matches(String query) {
    final text = plainPinyin(query.trim().toLowerCase());
    return '$han ${plainPinyin(pinyin)} $english'.toLowerCase().contains(text);
  }
}

/// "píngguǒ" -> "pingguo"
String plainPinyin(String text) {
  const marks = {
    'āáǎà': 'a',
    'ēéěè': 'e',
    'īíǐì': 'i',
    'ōóǒò': 'o',
    'ūúǔùüǖǘǚǜ': 'u',
  };
  return text.split('').map((char) {
    for (final entry in marks.entries) {
      if (entry.key.contains(char)) return entry.value;
    }
    return char;
  }).join();
}
