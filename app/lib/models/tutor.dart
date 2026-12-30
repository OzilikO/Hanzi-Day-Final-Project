/// The next lesson from the tutor (POST /api/tutor/plan).
class TutorPlan {
  const TutorPlan({
    required this.topic,
    required this.message,
    required this.steps,
    required this.byAgent,
  });

  final String topic;
  final String message;
  final List<TutorStep> steps;

  /// Made by the AI agent; false: by the server's fixed rules.
  final bool byAgent;

  factory TutorPlan.fromJson(Map<String, dynamic> json) => TutorPlan(
    topic: json['topic'] as String,
    message: json['message'] as String,
    byAgent: json['source'] != 'rules',
    steps: [
      for (final s in json['steps'] as List)
        TutorStep(
          kind: s['kind'] as String,
          word: s['word'] as String,
          pinyin: s['pinyin'] as String,
          english: s['english'] as String,
          reason: s['reason'] as String,
        ),
    ],
  );
}

class TutorStep {
  const TutorStep({
    required this.kind,
    required this.word,
    required this.pinyin,
    required this.english,
    required this.reason,
  });

  final String kind; // review, lesson, speak, write, find
  final String word; // empty for review
  final String pinyin;
  final String english;
  final String reason;
}

/// One bubble of the chat with the tutor.
class ChatMessage {
  const ChatMessage(this.text, {required this.fromLearner});

  final String text;
  final bool fromLearner;

  Map<String, String> toJson() => {
    'role': fromLearner ? 'user' : 'assistant',
    'content': text,
  };
}
