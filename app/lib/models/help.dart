import 'dart:convert';

/// A help text, and the page of the app that belongs to it.
class HelpTopic {
  const HelpTopic({
    required this.id,
    required this.title,
    required this.answer,
    this.button,
    this.page,
  });

  final String id;
  final String title;
  final String answer;
  final String? button;
  final String? page; // see HelpPage.open

  factory HelpTopic.fromJson(Map<String, dynamic> json) => HelpTopic(
    id: json['id'] as String,
    title: json['title'] as String,
    answer: json['answer'] as String,
    button: json['button'] as String?,
    page: json['page'] as String?,
  );

  /// The topics in assets/help.json, a copy of help-bot/help.json.
  static List<HelpTopic> parse(String text) => [
    for (final topic in (jsonDecode(text) as Map)['topics'] as List)
      HelpTopic.fromJson(topic as Map<String, dynamic>),
  ];
}

/// What the help bot found for a question (POST /api/help).
class HelpAnswer {
  const HelpAnswer({required this.topic, required this.others});

  final HelpTopic? topic; // null: it does not know
  final List<HelpTopic> others; // what else the question could mean

  factory HelpAnswer.fromJson(Map<String, dynamic> json) => HelpAnswer(
    topic: json['answer'] == null
        ? null
        : HelpTopic.fromJson(json['answer'] as Map<String, dynamic>),
    others: [
      for (final topic in json['others'] as List)
        HelpTopic.fromJson(topic as Map<String, dynamic>),
    ],
  );
}
