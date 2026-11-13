// This is a basic Flutter widget test.
//
// To perform an interaction with a widget in your test, use the WidgetTester
// utility in the flutter_test package. For example, you can send tap and scroll
// gestures. You can also use WidgetTester to find child widgets in the widget
// tree, read text, and verify that the values of widget properties are correct.

import 'package:flutter_test/flutter_test.dart';
import 'package:live_monitoring/main.dart';
import 'package:live_monitoring/providers/dashboard_provider.dart';
import 'package:provider/provider.dart';

void main() {
  testWidgets('app loads dashboard shell', (WidgetTester tester) async {
    await tester.pumpWidget(
      ChangeNotifierProvider(
        create: (_) => DashboardProvider()..loadData(),
        child: const LiveMonitoringApp(),
      ),
    );

    expect(find.text('Overview'), findsOneWidget);
  });
}
