import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:hanziday/main.dart';
import 'package:hanziday/services/ai_api.dart';
import 'package:hanziday/services/cloud_api.dart';
import 'package:hanziday/services/device_store.dart';
import 'package:hanziday/models/word.dart';
import 'package:hanziday/services/hands.dart';
import 'package:hanziday/services/handwriting.dart';
import 'package:hanziday/services/lips.dart';
import 'package:hanziday/services/photo_model.dart';
import 'package:hanziday/services/voice.dart';
import 'package:hanziday/state/app_state.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';

class FakeStore implements DeviceStore {
  FakeStore({this.token});

  String? token;
  ({String ai, String cloud}) servers = (
    ai: 'http://ai',
    cloud: 'http://cloud',
  );

  @override
  Future<({String ai, String cloud})> loadServers() async => servers;

  @override
  Future<void> saveServers({required String ai, required String cloud}) async =>
      servers = (ai: ai, cloud: cloud);

  @override
  Future<String?> loadToken() async => token;

  @override
  Future<void> saveToken(String? token) async => this.token = token;
}

class FakeVoice implements Voice {
  bool allowed = true;
  final List<Uint8List> played = [];
  Uint8List recording = Uint8List(44 + 32 * 2000); // two seconds

  @override
  Future<bool> startRecording() async => allowed;

  @override
  Future<Uint8List?> stopRecording() async => recording;

  @override
  Future<void> play(Uint8List wav) async => played.add(wav);
}

class FakeHandwriting implements HandwritingRecognizer {
  List<String> answer = [];
  List<List<InkPoint>> strokes = [];

  @override
  Future<List<String>> recognize(
    List<List<InkPoint>> strokes, {
    required double size,
  }) async {
    this.strokes = strokes;
    return answer;
  }
}

class FakeHandCamera implements HandCamera {
  final pictures = StreamController<HandsPicture>.broadcast(sync: true);

  @override
  Stream<HandsPicture> watch({void Function(double part)? onDownload}) =>
      pictures.stream;
}

class FakeLipCamera implements LipCamera {
  final pictures = StreamController<Lips?>.broadcast(sync: true);

  @override
  Stream<Lips?> watch({void Function(double part)? onDownload}) =>
      pictures.stream;
}

class FakePhotoModel implements PhotoModel {
  List<Guess>? answer; // null: the model does not work on this phone

  @override
  Future<List<Guess>> recognize(
    Uint8List photo, {
    void Function(double part)? onDownload,
  }) async => answer ?? (throw StateError('no model'));
}

/// Both servers in memory: answers like the real ones and keeps the requests.
class FakeServers {
  final List<http.Request> requests = [];
  bool offline = false;
  bool tokenEnded = false;

  /// The status of the tutor's answers: 200, or an error like 503.
  int tutorStatus = 200;

  /// The ids of the topics that the help bot finds.
  ({String? answer, List<String> others}) help = (answer: null, others: []);
  int helpStatus = 200;
  List<Map<String, dynamic>> steps = [];
  final Map<String, dynamic> profile = {
    'username': 'ozan',
    'display_name': 'Ozan',
    'level': 'beginner',
    'avatar': 'tiger',
    'daily_goal': 5,
    'created': '2027-01-01T10:00:00+03:00',
  };
  List<Map<String, dynamic>> words = [];
  List<Map<String, dynamic>> guesses = [];
  Map<String, String> translations = {};
  List<Map<String, dynamic>>? lipResults; // for the last syllable

  late final client = MockClient(_answer);

  Iterable<String> get log => requests.map((r) => '${r.method} ${r.url.path}');

  http.Request last(String path) =>
      requests.lastWhere((r) => r.url.path == path);

  static Map<String, dynamic> word(
    int id,
    String han,
    String pinyin,
    String english, {
    String stage = 'new',
  }) => {
    'id': id,
    'han': han,
    'pinyin': pinyin,
    'english': english,
    'label': '',
    'category': 'kitchen',
    'times_captured': 1,
    'has_photo': false,
    'stage': stage,
    'strength': stage == 'new' ? 0 : 80,
    'due': '2026-01-01T10:00:00+03:00', // in the past: always due
    'created': '2027-01-01T10:00:00+03:00',
    'intervals': {
      'again': '1 min',
      'hard': '6 min',
      'good': '10 min',
      'easy': '8 days',
    },
  };

  Map<String, dynamic>? handwriting; // null: an empty sheet of paper

  Future<http.Response> _answer(http.Request request) async {
    if (offline) throw http.ClientException('no network');
    requests.add(request);
    http.Response json(Object body, [int status = 200]) => http.Response.bytes(
      utf8.encode(jsonEncode(body)),
      status,
      headers: {'content-type': 'application/json'},
    );
    final path = request.url.path;
    final open = request.url.host == 'ai' || path.startsWith('/api/auth/');
    if (!open &&
        (tokenEnded || request.headers['Authorization'] != 'Token secret')) {
      return json({'error': 'Invalid token.'}, 401);
    }
    switch ('${request.method} $path') {
      case 'POST /api/auth/signup':
        return json({'token': 'secret', 'profile': profile}, 201);
      case 'POST /api/auth/login':
        final password = (jsonDecode(request.body) as Map)['password'];
        return password == 'right-password'
            ? json({'token': 'secret', 'profile': profile})
            : json({'error': 'Wrong user name or password.'}, 401);
      case 'GET /api/me':
        return json(profile);
      case 'PATCH /api/me':
        profile.addAll(jsonDecode(request.body) as Map<String, dynamic>);
        return json(profile);
      case 'GET /api/words':
        return json(words);
      case 'GET /api/reviews':
        return json({'total': words.length, 'words': words});
      case 'GET /api/progress':
        return json({
          'total_words': words.length,
          'stages': {'new': words.length, 'learning': 0, 'mastered': 0},
          'due': words.length,
          'streak': 3,
          'practised_today': 2,
          'week': [
            for (var d = 1; d <= 7; d++)
              {'date': '2027-01-0$d', 'words': d == 7 ? words.length : 0},
          ],
          'averages': {'writing': null, 'pronunciation': 78},
          'hardest': [for (final w in words.take(1)) w['id']],
          'interests': [
            {'category': 'kitchen', 'count': 4},
          ],
        });
      case 'POST /api/recognize':
        return json({'model': 'fake', 'guesses': guesses});
      case 'POST /api/handwriting':
        return handwriting == null
            ? json({'error': 'I can\'t see any writing.'}, 422)
            : json(handwriting!);
      case 'GET /api/speak':
        return http.Response.bytes([82, 73, 70, 70], 200);
      case 'GET /api/translate':
        final han = translations[request.url.queryParameters['text']];
        return han == null
            ? json({'error': 'No translation found.'}, 404)
            : json({'han': han, 'pinyin': '', 'source': 'test/model'});
      case 'GET /api/lesson':
        return json(lesson(request.url.queryParameters['word']!));
      case 'POST /api/tutor/plan':
        return json({
          'source': 'test/model',
          'topic': 'Kitchen',
          'message': 'Let’s set the table!',
          'steps': steps,
        });
      case 'POST /api/tutor/chat':
        return tutorStatus == 200
            ? json({
                'source': 'test/model',
                'reply': '你好 (nǐ hǎo) means hello.',
              })
            : json({'error': 'The tutor chat is off.'}, tutorStatus);
      case 'POST /api/help':
        final topics = {
          for (final topic
              in (jsonDecode(File('assets/help.json').readAsStringSync())
                      as Map)['topics']
                  as List)
            (topic as Map)['id']: topic,
        };
        return helpStatus == 200
            ? json({
                'answer': topics[help.answer],
                'others': [for (final id in help.others) topics[id]],
              })
            : json({'error': 'The help bot does not answer now.'}, helpStatus);
      case 'POST /api/pronunciation':
        return json({
          'word': '苹果',
          'overall_score': 78,
          'status': 'warn',
          'heard': '苹果',
          'syllables': [
            {
              'han': '苹',
              'pinyin': 'píng',
              'score': 95,
              'status': 'good',
              'feedback': 'good',
            },
            {
              'han': '果',
              'pinyin': 'guǒ',
              'score': 61,
              'status': 'warn',
              'feedback': 'tone 3 too flat.',
              'lips': ?lipResults,
            },
          ],
        });
    }
    if (path.endsWith('/review')) {
      final id = int.parse(path.split('/')[3]);
      return json(words.firstWhere((w) => w['id'] == id));
    }
    if (path.endsWith('/practices')) return json({}, 201);
    return json({'error': 'Not found: $path'}, 404);
  }

  static Map<String, dynamic> lesson(String word) => {
    'word': word,
    'category': 'kitchen',
    'measure': {'han': '一个$word', 'pinyin': 'yī gè …', 'word': '个'},
    'example': {
      'han': '我的$word是白色的。',
      'pinyin': 'wǒ de …',
      'english': 'My cup is white.',
    },
    'characters': [
      for (final han in word.split(''))
        {
          'han': han,
          'pinyin': 'bēi',
          'meaning': 'meaning of $han',
          'radical': '木',
          'parts': '',
          'origin': '',
          'strokes': [
            'M 100 500 L 900 500 L 900 440 L 100 440 Z',
            'M 480 800 L 540 800 L 540 100 Q 510 90 480 100 Z',
          ],
          'medians': [
            [
              [100, 470],
              [900, 470],
            ],
            [
              [510, 800],
              [510, 100],
            ],
          ],
        },
    ],
  };
}

/// The app with fakes for everything outside of it.
class TestApp {
  TestApp({String? token}) : store = FakeStore(token: token) {
    state = AppState(
      store: store,
      cloud: CloudApi(baseUrl: '', client: servers.client),
      ai: AiApi(baseUrl: '', client: servers.client),
      voice: voice,
      handwriting: handwriting,
      photoModel: photoModel,
      handCamera: handCamera,
      lipCamera: lipCamera,
    );
  }

  final FakeStore store;
  final servers = FakeServers();
  final voice = FakeVoice();
  final handwriting = FakeHandwriting();
  final photoModel = FakePhotoModel();
  final handCamera = FakeHandCamera();
  final lipCamera = FakeLipCamera();
  late final AppState state;

  /// Start on a small phone (360 x 640), where layouts overflow first.
  /// [bars]: the heights of the status bar and the navigation bar.
  Future<void> start(
    WidgetTester tester, {
    Size size = const Size(360, 640),
    ({double top, double bottom}) bars = (top: 0, bottom: 0),
  }) {
    final padding = FakeViewPadding(top: bars.top * 3, bottom: bars.bottom * 3);
    tester.view
      ..physicalSize = size * 3
      ..devicePixelRatio = 3
      ..padding = padding
      ..viewPadding = padding;
    addTearDown(tester.view.reset);
    return tester.runAsync(state.start).then((_) async {
      await tester.pumpWidget(HanziDayApp(state: state));
      await tester.pumpAndSettle();
    });
  }
}

/// Scroll to a widget and tap it.
Future<void> tapOn(WidgetTester tester, Finder finder) async {
  await tester.scrollUntilVisible(
    finder,
    120,
    scrollable: find.byType(Scrollable).hitTestable().first,
  );
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  await tester.tap(finder);
  await tester.pumpAndSettle();
}
