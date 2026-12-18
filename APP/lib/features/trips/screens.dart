import 'dart:io';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';
import 'package:path_provider/path_provider.dart';
import 'package:signature/signature.dart';
import 'providers.dart';
import 'trip.dart';

class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});
  @override
  ConsumerState<LoginScreen> createState() => _LoginState();
}

class _LoginState extends ConsumerState<LoginScreen> {
  final _u = TextEditingController(), _p = TextEditingController();
  String? _err;
  bool _busy = false;

  Future<void> _go() async {
    setState(() { _busy = true; _err = null; });
    try {
      await ref.read(authProvider.notifier).login(_u.text.trim(), _p.text);
    } on DioException catch (e) {
      _err = e.response?.statusCode == 401 ? 'Sai tài khoản hoặc mật khẩu' : 'Không kết nối được server';
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext c) => Scaffold(
        body: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
            const Text('Tolead Driver', style: TextStyle(fontSize: 28, fontWeight: FontWeight.bold)),
            const SizedBox(height: 24),
            TextField(controller: _u, keyboardType: TextInputType.phone,
                decoration: const InputDecoration(labelText: 'Số điện thoại')),
            TextField(controller: _p, obscureText: true,
                decoration: const InputDecoration(labelText: 'Mật khẩu')),
            if (_err != null) Text(_err!, style: const TextStyle(color: Colors.red)),
            const SizedBox(height: 16),
            FilledButton(onPressed: _busy ? null : _go, child: const Text('Đăng nhập')),
          ]),
        ),
      );
}

class TripsScreen extends ConsumerWidget {
  const TripsScreen({super.key});
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final trips = ref.watch(tripsProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Chuyến của tôi'), actions: [
        IconButton(icon: const Icon(Icons.logout),
            onPressed: () => ref.read(authProvider.notifier).logout()),
      ]),
      body: trips.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(child: TextButton(
            onPressed: () => ref.invalidate(tripsProvider), child: const Text('Lỗi tải, thử lại'))),
        data: (list) => RefreshIndicator(
          onRefresh: () async => ref.invalidate(tripsProvider),
          child: list.isEmpty
              ? ListView(children: const [Padding(padding: EdgeInsets.all(32), child: Text('Chưa có chuyến'))])
              : ListView(children: [
                  for (final t in list)
                    ListTile(
                      title: Text(t.code),
                      subtitle: Text('${t.statusDisplay} · ${t.pickupTotal} điểm lấy · ${t.deliveryTotal} điểm giao'),
                      trailing: const Icon(Icons.chevron_right),
                      onTap: () => Navigator.push(context,
                          MaterialPageRoute(builder: (_) => TripDetailScreen(code: t.code))),
                    ),
                ]),
        ),
      ),
    );
  }
}

class TripDetailScreen extends ConsumerWidget {
  final String code;
  const TripDetailScreen({super.key, required this.code});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final trip = ref.watch(tripProvider(code));
    return Scaffold(
      appBar: AppBar(title: Text(code)),
      body: trip.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(child: Text('Lỗi: $e')),
        data: (t) => ListView(padding: const EdgeInsets.all(16), children: [
          Text(t.statusDisplay, style: Theme.of(context).textTheme.titleLarge),
          Text('Tải trọng: ${t.weight ?? '-'} kg'),
          if (t.sealNumber != null) Text('Seal: ${t.sealNumber}'),
          const Divider(),
          const Text('Điểm lấy hàng', style: TextStyle(fontWeight: FontWeight.bold)),
          for (final p in t.pickups)
            ListTile(dense: true, leading: Icon(p.done ? Icons.check_circle : Icons.circle_outlined),
                title: Text('${p.sequence}. ${p.name}')),
          const Text('Điểm giao hàng', style: TextStyle(fontWeight: FontWeight.bold)),
          for (final d in t.deliveries)
            ListTile(dense: true, leading: Icon(d.done ? Icons.check_circle : Icons.circle_outlined),
                title: Text('${d.sequence}. ${d.name}'),
                subtitle: Text(d.coordinatorSigned ? 'Điều phối đã ký' : 'Chờ điều phối ký')),
          const Divider(),
          _Actions(trip: t, onDone: () => ref.invalidate(tripProvider(code))),
        ]),
      ),
    );
  }
}

/// Nút bấm theo trạng thái chuyến, gọi đúng PICKUP_NEXT / DELIVERY_NEXT của services.py
class _Actions extends ConsumerWidget {
  final Trip trip;
  final VoidCallback onDone;
  const _Actions({required this.trip, required this.onDone});

  Future<void> _post(BuildContext c, WidgetRef ref, String path, Map<String, dynamic> data,
      {bool multipart = false}) async {
    try {
      await ref.read(apiProvider).dio
          .post('/driver/trips/${trip.code}/$path', data: multipart ? FormData.fromMap(data) : data);
      onDone();
    } on DioException catch (e) {
      final msg = e.response?.data is Map ? e.response!.data['detail'] ?? e.response!.data : e.message;
      if (c.mounted) ScaffoldMessenger.of(c).showSnackBar(SnackBar(content: Text('$msg')));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    switch (trip.status) {
      case 'at_OEM':
        return FilledButton(onPressed: () => _post(context, ref, 'pickup/', {'status': 'wait_for_picking'}),
            child: const Text('Đã đến điểm lấy'));
      case 'wait_for_picking':
        return FilledButton(onPressed: () => _post(context, ref, 'pickup/', {'status': 'leaving_OEM'}),
            child: const Text('Bắt đầu lấy hàng'));
      case 'leaving_OEM':
        return FilledButton(onPressed: () => _finishPickup(context, ref),
            child: const Text('Lấy xong (chụp ảnh lô hàng)'));
      case 'in_transit':
        return FilledButton(onPressed: () => _post(context, ref, 'delivery/', {'status': 'arrived'}),
            child: const Text('Vào điểm giao'));
      case 'arrived':
        return FilledButton(onPressed: () => _post(context, ref, 'delivery/', {'status': 'delivered'}),
            child: const Text('Bắt đầu giao hàng'));
      case 'delivered':
        final cur = trip.deliveries.where((d) => d.sequence == trip.currentDelivery).firstOrNull;
        return Column(children: [
          if (cur != null)
            OutlinedButton(onPressed: () => _sign(context, ref, cur.sequence),
                child: const Text('Người nhận ký ePOD')),
          FilledButton(onPressed: () => _post(context, ref, 'delivery/', {'status': 'completed'}),
              child: const Text('Giao xong')),
        ]);
      default:
        return Text('Trạng thái "${trip.statusDisplay}" chưa có thao tác trên app.');
    }
  }

  Future<void> _finishPickup(BuildContext c, WidgetRef ref) async {
    final x = await ImagePicker().pickImage(source: ImageSource.camera, imageQuality: 80, maxWidth: 1600);
    if (x == null) return;
    final isLast = trip.currentPickup >= trip.pickupTotal;
    String seal = '';
    if (isLast && c.mounted) {
      final ctrl = TextEditingController();
      final ok = await showDialog<bool>(
        context: c,
        builder: (_) => AlertDialog(
          title: const Text('Số seal của chuyến'),
          content: TextField(controller: ctrl),
          actions: [TextButton(onPressed: () => Navigator.pop(c, true), child: const Text('OK'))],
        ),
      );
      if (ok != true || ctrl.text.trim().isEmpty) return;
      seal = ctrl.text.trim();
    }
    if (!c.mounted) return;
    await _post(c, ref, 'pickup/', {
      'status': 'in_transit',
      'seal_number': seal,
      'cargo_image': await MultipartFile.fromFile(x.path, filename: 'cargo.jpg'),
    }, multipart: true);
  }

  Future<void> _sign(BuildContext c, WidgetRef ref, int seq) async {
    final path = await Navigator.push<String>(c, MaterialPageRoute(builder: (_) => const SignatureScreen()));
    if (path == null || !c.mounted) return;
    await _post(c, ref, 'deliveries/$seq/signature/',
        {'signature_image': await MultipartFile.fromFile(path, filename: 'sig.png')}, multipart: true);
  }
}

class SignatureScreen extends StatefulWidget {
  const SignatureScreen({super.key});
  @override
  State<SignatureScreen> createState() => _SigState();
}

class _SigState extends State<SignatureScreen> {
  final _c = SignatureController(penStrokeWidth: 3, exportBackgroundColor: Colors.white);

  Future<void> _save() async {
    if (_c.isEmpty) return;
    final bytes = await _c.toPngBytes();
    final f = await File('${(await getTemporaryDirectory()).path}/sig_${DateTime.now().millisecondsSinceEpoch}.png')
        .writeAsBytes(bytes!);
    if (mounted) Navigator.pop(context, f.path);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Chữ ký người nhận')),
        body: Column(children: [
          Expanded(child: Signature(controller: _c, backgroundColor: Colors.white)),
          Row(mainAxisAlignment: MainAxisAlignment.spaceEvenly, children: [
            TextButton(onPressed: _c.clear, child: const Text('Xóa')),
            FilledButton(onPressed: _save, child: const Text('Xác nhận')),
          ]),
        ]),
      );
}