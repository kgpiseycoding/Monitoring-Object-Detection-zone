import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../providers/dashboard_provider.dart';

class DetectionEventsScreen extends StatelessWidget {
  const DetectionEventsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final events = context.watch<DashboardProvider>().events;
    return Padding(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Detection Events', style: Theme.of(context).textTheme.headlineMedium),
          const SizedBox(height: 16),
          Expanded(
            child: events.isEmpty
                ? const Center(child: Text('No events recorded'))
                : ListView.builder(
                    itemCount: events.length,
                    itemBuilder: (context, index) {
                      final event = events[index];
                      return Card(
                        child: ListTile(
                          leading: const Icon(Icons.notifications_active_rounded, color: Colors.red),
                          title: Text('${event.objectName} / ${event.eventType}'),
                          subtitle: Text('${event.cameraName} - ${event.zoneName} - ${event.timestamp.toLocal()}'),
                          trailing: Text('ID ${event.id}'),
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}
