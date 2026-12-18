import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class TokenStorage {
  static const _s = FlutterSecureStorage();
  Future<String?> get access => _s.read(key: 'access');
  Future<String?> get refresh => _s.read(key: 'refresh');
  Future<void> save(String access, [String? refresh]) async {
    await _s.write(key: 'access', value: access);
    if (refresh != null) await _s.write(key: 'refresh', value: refresh);
  }
  Future<void> clear() => _s.deleteAll();
}