import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// What is kept on the phone: the server addresses and the login token.
/// The token is stored encrypted, the password is never stored.
///
/// The addresses can also be given at build time:
///   flutter run --dart-define=AI_URL=http://192.168.1.39:5000
class DeviceStore {
  static const defaultAiUrl = String.fromEnvironment(
    'AI_URL',
    defaultValue: 'http://192.168.1.39:5000',
  );
  static const defaultCloudUrl = String.fromEnvironment(
    'CLOUD_URL',
    defaultValue: 'https://hanziday.belgiumcentral.cloudapp.azure.com',
  );

  static const _secure = FlutterSecureStorage();

  Future<({String ai, String cloud})> loadServers() async {
    final prefs = await SharedPreferences.getInstance();
    return (
      ai: prefs.getString('aiUrl') ?? defaultAiUrl,
      cloud: prefs.getString('cloudUrl') ?? defaultCloudUrl,
    );
  }

  Future<void> saveServers({required String ai, required String cloud}) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('aiUrl', ai);
    await prefs.setString('cloudUrl', cloud);
  }

  Future<String?> loadToken() async {
    try {
      return await _secure.read(key: 'token');
    } catch (_) {
      return null; // e.g. restored from a backup of another phone: log in again
    }
  }

  Future<void> saveToken(String? token) => token == null
      ? _secure.delete(key: 'token')
      : _secure.write(key: 'token', value: token);
}

/// "192.168.1.39:5000/" -> "http://192.168.1.39:5000", or null if it is not a
/// server address.
String? normalizeServerUrl(String text) {
  var value = text.trim();
  if (!value.contains('://')) value = 'http://$value';
  final uri = Uri.tryParse(value);
  if (uri == null ||
      !(uri.isScheme('http') || uri.isScheme('https')) ||
      uri.host.isEmpty) {
    return null;
  }
  return uri.origin;
}
