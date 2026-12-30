import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import 'package:hanziday/services/photo_model.dart';
import 'package:http/http.dart' as http;

/// Tries the photo model on a real phone, with its real download:
///
///     flutter run --release -t test_live/phone_model_check.dart
///
/// The photo is from COCO (its main object is a bowl).
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const Center(child: Text('…', textDirection: TextDirection.ltr)));
  final model = RtDetrModel();
  final photo = await http.get(
    Uri.parse('http://images.cocodataset.org/val2017/000000003501.jpg'),
  );
  if (photo.statusCode != 200) throw StateError('no test photo');
  for (var i = 0; i < 5; i++) {
    final watch = Stopwatch()..start();
    var last = -1;
    final words = await model.recognize(
      photo.bodyBytes,
      onDownload: (part) {
        final tenth = (part * 10).floor();
        if (tenth != last) debugPrint('CHECK download ${last = tenth}0%');
      },
    );
    debugPrint(
      'CHECK ${watch.elapsedMilliseconds} ms: '
      '${words.map((w) => '${w.han} ${w.english} ${w.score!.toStringAsFixed(2)}').join(', ')}',
    );
  }
  try {
    await model.recognize(Uint8List.fromList([1, 2, 3]));
  } on PlatformException catch (error) {
    debugPrint('CHECK not a photo -> ${error.code}');
  }
  debugPrint('CHECK done');
}
