import 'package:flutter/foundation.dart';

import '../models/profile.dart';
import '../models/results.dart';
import '../models/tutor.dart';
import '../models/word.dart';
import '../services/ai_api.dart';
import '../services/api_client.dart';
import '../services/cloud_api.dart';
import '../services/device_store.dart';
import '../services/hands.dart';
import '../services/handwriting.dart';
import '../services/lips.dart';
import '../services/photo_model.dart';
import '../services/voice.dart';

enum Session { loading, loggedOut, loggedIn }

/// The tabs of the home page.
enum HomeTab { today, words, progress }

/// Who is logged in, and their words and progress. Every screen reads it.
class AppState extends ChangeNotifier {
  AppState({
    required this.store,
    required this.cloud,
    required this.ai,
    required this.voice,
    required this.handwriting,
    required this.photoModel,
    required this.handCamera,
    required this.lipCamera,
  });

  final DeviceStore store;
  final CloudApi cloud;
  final AiApi ai;
  final Voice voice;
  final HandwritingRecognizer handwriting;
  final PhotoModel photoModel;
  final HandCamera handCamera;
  final LipCamera lipCamera;

  /// The learner wants the lips checked too, until the app is closed.
  bool watchLips = false;

  Session session = Session.loading;
  HomeTab tab = HomeTab.today;
  Profile? profile;
  List<SavedWord> words = const [];
  Progress? progress;

  /// Why the words could not be loaded; null when all is well.
  String? error;

  TutorPlan? plan;
  String? planError;
  bool planning = false;

  void showTab(HomeTab chosen) {
    tab = chosen;
    notifyListeners();
  }

  /// On start: continue with the saved login, if there is one.
  Future<void> start() async {
    final servers = await store.loadServers();
    ai.baseUrl = servers.ai;
    cloud.baseUrl = servers.cloud;
    cloud.token = await store.loadToken();
    if (cloud.token == null) {
      session = Session.loggedOut;
      notifyListeners();
      return;
    }
    session = Session.loggedIn;
    await refresh();
  }

  Future<void> signUp({
    required String username,
    required String password,
    required String displayName,
    required String level,
    required String avatar,
  }) => _enter(
    cloud.signUp(
      username: username,
      password: password,
      displayName: displayName,
      level: level,
      avatar: avatar,
    ),
  );

  Future<void> logIn(String username, String password) =>
      _enter(cloud.logIn(username, password));

  Future<void> _enter(Future<Profile> request) async {
    profile = await request;
    await store.saveToken(cloud.token);
    session = Session.loggedIn;
    await refresh();
  }

  Future<void> logOut() async {
    try {
      await cloud.logOut();
    } on ApiException {
      // Offline: the phone forgets the token anyway.
    }
    await _leave();
  }

  Future<void> deleteAccount(String password) async {
    await cloud.deleteAccount(password);
    await _leave();
  }

  /// Nothing of this learner may be visible to the next one.
  Future<void> _leave() async {
    cloud.token = null;
    await store.saveToken(null);
    tab = HomeTab.today;
    profile = null;
    progress = null;
    words = const [];
    error = null;
    plan = null;
    planError = null;
    planning = false;
    session = Session.loggedOut;
    notifyListeners();
  }

  /// Load profile, words and progress again.
  Future<void> refresh() async {
    final token = cloud.token;
    try {
      final loaded = await Future.wait([
        cloud.profile(),
        cloud.words(),
        cloud.progress(),
      ]);
      if (cloud.token != token) return; // logged out in the meantime
      profile = loaded[0] as Profile;
      words = loaded[1] as List<SavedWord>;
      progress = loaded[2] as Progress;
      error = null;
    } on ApiException catch (failure) {
      if (cloud.token != token) return;
      if (failure.statusCode == 401) return _leave(); // the token was ended
      error = failure.message;
    }
    notifyListeners();
  }

  Future<void> setServers({required String ai, required String cloud}) async {
    await store.saveServers(ai: ai, cloud: cloud);
    this.ai.baseUrl = ai;
    this.cloud.baseUrl = cloud;
    notifyListeners();
    if (session == Session.loggedIn) await refresh();
  }

  Future<void> updateProfile(Map<String, Object> changes) async {
    profile = await cloud.updateProfile(changes);
    notifyListeners();
  }

  /// The words for a photo: by the model on the phone, or by the AI server when
  /// that does not work (no internet for its download, an old phone).
  Future<({List<Guess> guesses, bool onPhone})> recognize(
    Uint8List photo, {
    void Function(double part)? onDownload,
  }) async {
    try {
      final guesses = await photoModel.recognize(photo, onDownload: onDownload);
      return (guesses: guesses, onPhone: true);
    } catch (error) {
      debugPrint('Photo model: $error');
      return (guesses: await ai.recognize(photo), onPhone: false);
    }
  }

  Future<SavedWord> saveWord(Guess guess, {Uint8List? photo}) async {
    final word = await cloud.saveWord(guess, photo: photo);
    await refresh();
    return word;
  }

  Future<void> deleteWord(SavedWord word) async {
    await cloud.deleteWord(word.id);
    await refresh();
  }

  SavedWord? wordById(int id) => words.where((w) => w.id == id).firstOrNull;

  SavedWord? wordByHan(String han) =>
      words.where((w) => w.han == han).firstOrNull;

  /// The steps of the plan that are still to do. A step is over when the word
  /// was found, nothing is due any more, or its word was deleted.
  List<TutorStep> get stepsToDo {
    final now = DateTime.now();
    return [
      for (final step in plan?.steps ?? const <TutorStep>[])
        if (switch (step.kind) {
          'review' => words.any((word) => !word.due.isAfter(now)),
          'find' => wordByHan(step.word) == null,
          _ => wordByHan(step.word) != null,
        })
          step,
    ];
  }

  /// Ask the tutor for the next lesson.
  Future<void> loadPlan() async {
    if (planning || profile == null || progress == null) return;
    final token = cloud.token;
    planning = true;
    planError = null;
    notifyListeners();
    TutorPlan? loaded;
    String? problem;
    try {
      loaded = await ai.tutorPlan(_learner());
    } on ApiException catch (failure) {
      problem = failure.message;
    }
    if (cloud.token != token) return; // another learner now
    plan = loaded ?? plan;
    planError = problem;
    planning = false;
    notifyListeners();
  }

  Future<String> askTutor(List<ChatMessage> messages) =>
      ai.tutorChat(_learner(), messages);

  /// What the tutor may know: words and numbers, but no name and no photos.
  Map<String, Object?> _learner() {
    final now = DateTime.now();
    return {
      'level': Profile.levels[profile!.level] ?? profile!.level,
      'daily_goal': profile!.dailyGoal,
      'practised_today': progress!.practisedToday,
      'writing_average': progress!.writingAverage,
      'pronunciation_average': progress!.pronunciationAverage,
      'hardest': [for (final id in progress!.hardest) ?wordById(id)?.han],
      'interests': [
        for (final (category, count) in progress!.interests)
          {'category': category, 'count': count},
      ],
      'words': [
        for (final word in words)
          {
            'han': word.han,
            'pinyin': word.pinyin,
            'english': word.english,
            'category': word.category,
            'stage': word.stage,
            'strength': word.strength,
            'due': !word.due.isAfter(now),
          },
      ],
    };
  }

  /// Play a word or sentence with the native voice.
  Future<void> speak(String text) async => voice.play(await ai.speak(text));
}
