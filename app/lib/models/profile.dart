/// The learner who is logged in (accounts/models.py on the cloud server).
class Profile {
  const Profile({
    required this.username,
    required this.displayName,
    required this.level,
    required this.avatar,
    required this.dailyGoal,
  });

  final String username;
  final String displayName;
  final String level;
  final String avatar;
  final int dailyGoal;

  static const levels = {
    'beginner': 'Complete beginner',
    'some_words': 'I know some words',
  };

  static const avatars = {
    'panda': '🐼',
    'tiger': '🐯',
    'dragon': '🐲',
    'rabbit': '🐰',
    'monkey': '🐵',
    'cat': '🐱',
  };

  String get emoji => avatars[avatar] ?? '🐼';

  factory Profile.fromJson(Map<String, dynamic> json) => Profile(
    username: json['username'] as String,
    displayName: json['display_name'] as String,
    level: json['level'] as String,
    avatar: json['avatar'] as String,
    dailyGoal: json['daily_goal'] as int,
  );
}
