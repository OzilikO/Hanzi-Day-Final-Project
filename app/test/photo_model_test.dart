import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:hanziday/services/photo_model.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// The Dart side of the photo model. The model itself needs a real phone: see
/// phone-benchmark/.
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final photo = Uint8List.fromList([1, 2, 3]);
  late Directory folder;
  late List<String> calls;

  setUp(() {
    folder = Directory.systemTemp.createTempSync('photo_model');
    calls = [];
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(RtDetrModel.channel, (call) async {
          calls.add(call.method);
          return call.method == 'load'
              ? null
              : [
                  [41, 0.9],
                  [45, 0.5],
                  [0, 0.4],
                  [2, 0.35],
                ];
        });
  });
  tearDown(() => folder.deleteSync(recursive: true));

  File modelFile() =>
      File('${folder.path}/${RtDetrModel.sha256Hex.substring(0, 12)}.onnx');

  test('three words with their scores; the model is loaded once', () async {
    modelFile().writeAsBytesSync([0]);
    final model = RtDetrModel(
      client: MockClient((_) async => fail('it is already on the phone')),
      folder: folder,
    );
    final words = await model.recognize(photo);
    expect(
      [for (final w in words) (w.han, w.english, w.category, w.score)],
      [
        ('杯子', 'cup', 'kitchen', 0.9),
        ('碗', 'bowl', 'kitchen', 0.5),
        ('人', 'person', 'person', 0.4),
      ],
    );
    await model.recognize(photo);
    expect(calls, ['load', 'detect', 'detect']);
  });

  test('a damaged download is thrown away and tried again', () async {
    var requests = 0;
    final parts = <double>[];
    final model = RtDetrModel(
      client: MockClient((request) async {
        requests++;
        expect(request.url, RtDetrModel.source);
        return http.Response('not the model', 200);
      }),
      folder: folder,
    );
    for (var i = 0; i < 2; i++) {
      await expectLater(
        model.recognize(photo, onDownload: parts.add),
        throwsFormatException,
      );
    }
    expect(requests, 2);
    expect(parts.last, 1);
    expect(folder.listSync(), isEmpty);
    expect(calls, isEmpty);
  });

  test('the words are those of the AI server, in the model’s order', () {
    List<Object?> words(Iterable<Object?> list) => [
      for (final w in list.cast<Map<String, dynamic>>())
        [w['han'], w['py'], w['en']],
    ];
    final mine =
        jsonDecode(File('assets/photo_words.json').readAsStringSync()) as List;
    final server = jsonDecode(
      File('../ai-server/recognition/coco_words.json').readAsStringSync(),
    ) as Map<String, dynamic>;
    expect(words(mine), words(server.values));
    expect([for (final w in mine) (w as Map)['label']], server.keys);
  });
}
