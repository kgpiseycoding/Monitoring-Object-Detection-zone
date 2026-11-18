import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../providers/dashboard_provider.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  double? _thresholdDraft;

  Future<void> _save(Map<String, dynamic> changes, String settingName) async {
    try {
      await context.read<DashboardProvider>().updateAppSettings(changes);
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not update $settingName: $error')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final settings = context.watch<DashboardProvider>().appSettings;
    final threshold = _thresholdDraft ?? settings.confidenceThreshold;

    return Padding(
      padding: const EdgeInsets.all(20),
      child: ListView(
        children: [
          Text('Settings', style: Theme.of(context).textTheme.headlineMedium),
          const SizedBox(height: 16),
          Card(
            child: SwitchListTile(
              secondary: const Icon(Icons.notifications_active),
              title: const Text('Alert notifications'),
              subtitle: const Text(
                'Play sound cues when Telegram detection alerts are delivered',
              ),
              value: settings.alertNotifications,
              onChanged: (value) =>
                  _save({'alert_notifications': value}, 'alert notifications'),
            ),
          ),
          Card(
            child: SwitchListTile(
              secondary: const Icon(Icons.shield_outlined),
              title: const Text('Restricted zone protection'),
              subtitle: const Text(
                'Create detection events and Telegram alerts for configured zones',
              ),
              value: settings.restrictedZoneProtection,
              onChanged: (value) => _save({
                'restricted_zone_protection': value,
              }, 'restricted zone protection'),
            ),
          ),
          Card(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Icon(Icons.speed),
                      const SizedBox(width: 16),
                      const Expanded(child: Text('Detection threshold')),
                      Text('${(threshold * 100).round()}%'),
                    ],
                  ),
                  Slider(
                    min: 0.05,
                    max: 0.95,
                    divisions: 18,
                    value: threshold.clamp(0.05, 0.95).toDouble(),
                    label: '${(threshold * 100).round()}%',
                    onChanged: (value) =>
                        setState(() => _thresholdDraft = value),
                    onChangeEnd: (value) async {
                      await _save({
                        'confidence_threshold': value,
                      }, 'detection threshold');
                      if (mounted) setState(() => _thresholdDraft = null);
                    },
                  ),
                  const Padding(
                    padding: EdgeInsets.only(left: 40, bottom: 8),
                    child: Text(
                      'Detections below this confidence are ignored by the detector.',
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
