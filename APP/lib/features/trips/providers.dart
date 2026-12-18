import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/api_client.dart';
import '../../core/token_storage.dart';
import 'trip.dart';

final tokenProvider = Provider((_) => TokenStorage());
final apiProvider = Provider((ref) => ApiClient(ref.read(tokenProvider)));

enum AuthStatus { unknown, out, inn }

class AuthNotifier extends Notifier<AuthStatus> {
  @override
  AuthStatus build() {
    ref.read(tokenProvider).access.then(
        (t) => state = t == null ? AuthStatus.out : AuthStatus.inn);
    return AuthStatus.unknown;
  }

  Future<void> login(String user, String pass) async {
    final res = await ref.read(apiProvider).dio
        .post('/auth/login/', data: {'username': user, 'password': pass});
    await ref.read(tokenProvider).save(res.data['access'], res.data['refresh']);
    state = AuthStatus.inn;
  }

  Future<void> logout() async {
    await ref.read(tokenProvider).clear();
    state = AuthStatus.out;
  }
}

final authProvider = NotifierProvider<AuthNotifier, AuthStatus>(AuthNotifier.new);

final tripsProvider = FutureProvider.autoDispose<List<Trip>>((ref) async {
  final res = await ref.read(apiProvider).dio.get('/driver/trips/');
  final list = res.data is Map ? res.data['results'] : res.data;
  return [for (final j in list) Trip.fromJson(j)];
});

final tripProvider = FutureProvider.autoDispose.family<Trip, String>((ref, code) async {
  final res = await ref.read(apiProvider).dio.get('/driver/trips/$code/');
  return Trip.fromJson(res.data);
});