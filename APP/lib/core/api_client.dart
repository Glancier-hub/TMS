import 'package:dio/dio.dart';
import 'config.dart';
import 'token_storage.dart';

class ApiClient {
  final TokenStorage tokens;
  late final Dio dio;

  ApiClient(this.tokens) {
    dio = Dio(BaseOptions(
      baseUrl: baseUrl,
      connectTimeout: const Duration(seconds: 10),
      receiveTimeout: const Duration(seconds: 30),
    ));
    dio.interceptors.add(InterceptorsWrapper(
      onRequest: (o, h) async {
        final t = await tokens.access;
        if (t != null) o.headers['Authorization'] = 'Bearer $t';
        h.next(o);
      },
      onError: (e, h) async {
        final isRefresh = e.requestOptions.path.contains('/auth/');
        final canRetry = e.requestOptions.data is! FormData;
        if (e.response?.statusCode == 401 && !isRefresh && canRetry && await _refresh()) {
          return h.resolve(await dio.fetch(e.requestOptions));
        }
        h.next(e);
      },
    ));
  }

  Future<bool> _refresh() async {
    final r = await tokens.refresh;
    if (r == null) return false;
    try {
      final res = await Dio(BaseOptions(baseUrl: baseUrl))
          .post('/auth/refresh/', data: {'refresh': r});
      await tokens.save(res.data['access'], res.data['refresh']);
      return true;
    } catch (_) {
      await tokens.clear();
      return false;
    }
  }
}