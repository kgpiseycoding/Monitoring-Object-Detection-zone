import 'package:flutter/material.dart';

class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(20),
      child: ListView(
        children: const [
          Card(
            child: ListTile(
              leading: Icon(Icons.notifications_active),
              title: Text('Alert notifications'),
              subtitle: Text('Enable push alerts and emergency sound cues'),
              trailing: Switch(value: true, onChanged: null),
            ),
          ),
          Card(
            child: ListTile(
              leading: Icon(Icons.shield_outlined),
              title: Text('Restricted zone protection'),
              subtitle: Text('Warn on entry and exit events inside restricted geometry'),
              trailing: Switch(value: true, onChanged: null),
            ),
          ),
          Card(
            child: ListTile(
              leading: Icon(Icons.speed),
              title: Text('Detection threshold'),
              subtitle: Text('Current confidence threshold: 0.35'),
            ),
          ),
        ],
      ),
    );
  }
}
