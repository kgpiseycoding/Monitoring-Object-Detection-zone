import 'package:flutter/material.dart';

import 'cameras/camera_management_screen.dart';
import 'dashboard/dashboard_screen.dart';
import 'events/detection_events_screen.dart';
import 'monitoring/live_monitoring_screen.dart';
import 'reports/reports_screen.dart';
import 'settings/settings_screen.dart';
import 'statistics/object_statistics_screen.dart';
import 'user/user_management_screen.dart';
import 'zones/detection_zone_screen.dart';

class AppShell extends StatefulWidget {
  const AppShell({super.key});

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  int _selectedIndex = 0;

  final List<_NavItem> navItems = const [
    _NavItem('Dashboard', Icons.dashboard_outlined),
    _NavItem('Live Monitoring', Icons.videocam_outlined),
    _NavItem('Camera Management', Icons.camera_alt_outlined),
    _NavItem('Detection Zones', Icons.crop_free_rounded),
    _NavItem('Detection Events', Icons.notifications_active_outlined),
    _NavItem('Object Statistics', Icons.bar_chart_rounded),
    _NavItem('Reports', Icons.receipt_long_rounded),
    _NavItem('Settings', Icons.settings_outlined),
    _NavItem('User Management', Icons.people_alt_outlined),
  ];

  final List<Widget> _screens = const [
    DashboardScreen(),
    LiveMonitoringScreen(),
    CameraManagementScreen(),
    DetectionZoneScreen(),
    DetectionEventsScreen(),
    ObjectStatisticsScreen(),
    ReportsScreen(),
    SettingsScreen(),
    UserManagementScreen(),
  ];

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Row(
        children: [
          NavigationRail(
            extended: false,
            selectedIndex: _selectedIndex,
            onDestinationSelected: (index) => setState(() => _selectedIndex = index),
            labelType: NavigationRailLabelType.all,
            destinations: navItems
                .map((item) => NavigationRailDestination(
                      icon: Icon(item.icon),
                      label: Text(item.label),
                    ))
                .toList(),
          ),
          Expanded(
            child: AnimatedSwitcher(
              duration: const Duration(milliseconds: 220),
              child: _screens[_selectedIndex],
            ),
          ),
        ],
      ),
    );
  }
}

class _NavItem {
  final String label;
  final IconData icon;
  const _NavItem(this.label, this.icon);
}
