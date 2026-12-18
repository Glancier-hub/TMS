import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:tolead_driver/main.dart';

void main() {
  testWidgets('App khởi động được', (WidgetTester tester) async {
    await tester.pumpWidget(const ProviderScope(child: App()));

    // Chỉ kiểm tra app dựng được
    expect(find.byType(MaterialApp), findsOneWidget);
  });
}