import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'features/trips/providers.dart';
import 'features/trips/screens.dart';

void main() => runApp(const ProviderScope(child: App()));

class App extends ConsumerWidget {
  const App({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) => MaterialApp(
        title: 'Tolead Driver',
        theme: ThemeData(colorSchemeSeed: Colors.indigo, useMaterial3: true),
        home: switch (ref.watch(authProvider)) {
          AuthStatus.unknown => const Scaffold(
              body: Center(child: CircularProgressIndicator()),
            ),
          AuthStatus.out => const LoginScreen(),
          AuthStatus.inn => const TripsScreen(),
        },
      );
}