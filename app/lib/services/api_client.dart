import 'dart:convert';

import 'package:http/http.dart' as http;

/// An error from a server, with a message that can be shown to the learner.
class ApiException implements Exception {
  const ApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode; // null: the server was not reached

  @override
  String toString() => message;
}

/// What both servers have in common: sending requests, and turning every
/// problem into an [ApiException] with a readable text.
abstract class ApiClient {
  ApiClient({required this.name, required this.baseUrl, http.Client? client})
    : _client = client ?? http.Client();

  final String name; // for the error text: "the AI server"
  String baseUrl;
  final http.Client _client;

  /// Added to every request, e.g. the login token.
  Map<String, String> get headers => const {};

  Uri url(String path, [Map<String, String>? query]) =>
      Uri.parse('$baseUrl$path').replace(queryParameters: query);

  Future<http.Response> send(
    http.BaseRequest request, {
    Duration timeout = const Duration(seconds: 15),
  }) async {
    request.headers.addAll(headers);
    final http.Response response;
    try {
      response = await _client
          .send(request)
          .then(http.Response.fromStream)
          .timeout(timeout);
    } catch (_) {
      throw ApiException(
        'Can’t reach $name. Check that it is running and that its address '
        'is right (Profile → Servers).',
      );
    }
    if (response.statusCode >= 200 && response.statusCode < 300) {
      return response;
    }
    throw ApiException(_errorText(response), statusCode: response.statusCode);
  }

  /// A request with an optional JSON body.
  Future<http.Response> json(
    String method,
    String path, {
    Object? body,
    Map<String, String>? query,
    Duration timeout = const Duration(seconds: 15),
  }) {
    final request = http.Request(method, url(path, query));
    if (body != null) {
      request.headers['Content-Type'] = 'application/json';
      request.body = jsonEncode(body);
    }
    return send(request, timeout: timeout);
  }

  /// The servers answer errors with {"error": "..."}.
  String _errorText(http.Response response) {
    try {
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (body is Map && body['error'] is String) {
        return body['error'] as String;
      }
    } on FormatException {
      // Not JSON, e.g. an HTML error page.
    }
    return 'Something went wrong on $name (HTTP ${response.statusCode}).';
  }

  static T decode<T>(http.Response response) =>
      jsonDecode(utf8.decode(response.bodyBytes)) as T;
}
