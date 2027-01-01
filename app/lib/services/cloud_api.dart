import 'dart:typed_data';

import 'package:http/http.dart' as http;

import '../models/help.dart';
import '../models/profile.dart';
import '../models/results.dart';
import '../models/word.dart';
import 'api_client.dart';

/// The Django server: account, saved words, reviews and progress.
class CloudApi extends ApiClient {
  CloudApi({required super.baseUrl, super.client})
    : super(name: 'the cloud server');

  String? token;

  @override
  Map<String, String> get headers => {
    if (token != null) 'Authorization': 'Token $token',
  };

  /// Create an account. Keeps the token for the next requests.
  Future<Profile> signUp({
    required String username,
    required String password,
    required String displayName,
    required String level,
    required String avatar,
  }) => _session('/api/auth/signup', {
    'username': username,
    'password': password,
    if (displayName.isNotEmpty) 'display_name': displayName,
    'level': level,
    'avatar': avatar,
  });

  Future<Profile> logIn(String username, String password) =>
      _session('/api/auth/login', {'username': username, 'password': password});

  Future<Profile> _session(String path, Map<String, String> body) async {
    token = null; // an old token would be refused before the login is read
    final response = await json('POST', path, body: body);
    final data = ApiClient.decode<Map<String, dynamic>>(response);
    token = data['token'] as String;
    return Profile.fromJson(data['profile'] as Map<String, dynamic>);
  }

  Future<void> logOut() => json('POST', '/api/auth/logout');

  Future<void> deleteAccount(String password) =>
      json('DELETE', '/api/me', body: {'password': password});

  Future<Profile> profile() async =>
      Profile.fromJson(ApiClient.decode(await json('GET', '/api/me')));

  Future<Profile> updateProfile(Map<String, Object> changes) async =>
      Profile.fromJson(
        ApiClient.decode(await json('PATCH', '/api/me', body: changes)),
      );

  /// A question about the app, for the help bot.
  Future<HelpAnswer> askHelp(String question) async => HelpAnswer.fromJson(
    ApiClient.decode(
      await json(
        'POST',
        '/api/help',
        body: {'question': question},
        timeout: const Duration(seconds: 20),
      ),
    ),
  );

  Future<List<SavedWord>> words() async =>
      _words(ApiClient.decode<List>(await json('GET', '/api/words')));

  Future<SavedWord> saveWord(Guess guess, {Uint8List? photo}) async {
    final request = http.MultipartRequest('POST', url('/api/words'))
      ..fields.addAll({
        'han': guess.han,
        'pinyin': guess.pinyin,
        'english': guess.english,
        'label': guess.label,
        'category': guess.category,
      });
    if (photo != null) {
      request.files.add(
        http.MultipartFile.fromBytes('photo', photo, filename: 'photo.jpg'),
      );
    }
    return SavedWord.fromJson(
      ApiClient.decode(
        await send(request, timeout: const Duration(seconds: 40)),
      ),
    );
  }

  Future<void> deleteWord(int id) => json('DELETE', '/api/words/$id');

  /// For Image.network, together with [headers].
  String photoUrl(int id) => url('/api/words/$id/photo').toString();

  /// The words to review now.
  Future<List<SavedWord>> reviews() async {
    final body = ApiClient.decode<Map<String, dynamic>>(
      await json('GET', '/api/reviews'),
    );
    return _words(body['words'] as List);
  }

  Future<SavedWord> review(int id, String rating) async => SavedWord.fromJson(
    ApiClient.decode(
      await json('POST', '/api/words/$id/review', body: {'rating': rating}),
    ),
  );

  Future<void> savePractice(
    int id, {
    required String kind,
    required int score,
    required List<Map<String, dynamic>> details,
  }) => json(
    'POST',
    '/api/words/$id/practices',
    body: {'kind': kind, 'score': score, 'details': details},
  );

  Future<Progress> progress() async =>
      Progress.fromJson(ApiClient.decode(await json('GET', '/api/progress')));

  static List<SavedWord> _words(List items) => [
    for (final w in items) SavedWord.fromJson(w as Map<String, dynamic>),
  ];
}
