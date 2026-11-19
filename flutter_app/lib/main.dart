import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'core/theme.dart';
import 'providers/dashboard_provider.dart';
import 'screens/app_shell.dart';
import 'services/api_service.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await ApiService.initialize();
  runApp(
    ChangeNotifierProvider(
      create: (_) => DashboardProvider()..loadData(),
      child: const LiveMonitoringApp(),
    ),
  );
}

class LiveMonitoringApp extends StatelessWidget {
  const LiveMonitoringApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: 'Live Monitoring System',
      theme: AppTheme.dark(),
      home: const AppShell(),
    );
  }
}
