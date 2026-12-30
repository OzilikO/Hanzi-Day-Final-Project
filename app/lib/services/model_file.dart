import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:http/http.dart' as http;
import 'package:path_provider/path_provider.dart';

/// A ready-made model that is downloaded once and then kept on the phone.
class ModelFile {
  const ModelFile({
    required this.url,
    required this.sha256Hex,
    required this.extension,
  });

  final String url; // a fixed version, so the model can't change unnoticed
  final String sha256Hex;
  final String extension;

  static const _patience = Duration(seconds: 20);

  String get name => '${sha256Hex.substring(0, 12)}.$extension';

  /// The path of the file; downloads it the first time. [onDownload] is called
  /// with 0 to 1. [folder] and [client] are for tests.
  Future<String> get({
    void Function(double part)? onDownload,
    Directory? folder,
    http.Client? client,
  }) async {
    final place = folder ?? await getApplicationSupportDirectory();
    final file = File('${place.path}/$name');
    if (file.existsSync()) return file.path;

    final part = File('${file.path}.part');
    final sink = part.openWrite();
    final web = client ?? http.Client();
    try {
      final response = await web
          .send(http.Request('GET', Uri.parse(url)))
          .timeout(_patience);
      if (response.statusCode != 200) {
        throw HttpException('status ${response.statusCode}: $url');
      }
      final size = response.contentLength ?? 0;
      var received = 0;
      Digest? digest;
      final hash = sha256.startChunkedConversion(
        ChunkedConversionSink.withCallback((all) => digest = all.single),
      );
      await for (final bytes in response.stream.timeout(_patience)) {
        sink.add(bytes);
        hash.add(bytes);
        received += bytes.length;
        if (size > 0) onDownload?.call(received / size);
      }
      hash.close();
      await sink.close();
      if (digest.toString() != sha256Hex) {
        throw const FormatException('The model file is damaged.');
      }
      await part.rename(file.path); // appears only when complete
      return file.path;
    } catch (_) {
      await sink.close();
      if (part.existsSync()) part.deleteSync();
      rethrow;
    } finally {
      if (client == null) web.close();
    }
  }
}
