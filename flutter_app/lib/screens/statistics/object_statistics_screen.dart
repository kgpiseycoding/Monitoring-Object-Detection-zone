import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../providers/dashboard_provider.dart';
import '../../widgets/metric_card.dart';

class ObjectStatisticsScreen extends StatelessWidget {
  const ObjectStatisticsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<DashboardProvider>();
    final stats = provider.stats;
    final objectCounts = <String, int>{};
    final cameraCounts = <String, int>{};
    for (final event in provider.events) {
      objectCounts.update(
        event.objectName,
        (count) => count + 1,
        ifAbsent: () => 1,
      );
      cameraCounts.update(
        event.cameraName,
        (count) => count + 1,
        ifAbsent: () => 1,
      );
    }

    final sortedObjects = objectCounts.entries.toList()
      ..sort((first, second) => second.value.compareTo(first.value));
    final sortedCameras = cameraCounts.entries.toList()
      ..sort((first, second) => second.value.compareTo(first.value));
    final maxObjectCount = sortedObjects.isEmpty
        ? 1
        : sortedObjects.first.value;
    final maxCameraCount = sortedCameras.isEmpty
        ? 1
        : sortedCameras.first.value;
    final enterCount = provider.events
        .where((event) => event.eventType.toUpperCase() == 'ENTER')
        .length;
    final exitCount = provider.events
        .where((event) => event.eventType.toUpperCase() == 'EXIT')
        .length;

    return SingleChildScrollView(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  'Object Statistics',
                  style: Theme.of(context).textTheme.headlineMedium,
                ),
              ),
              IconButton(
                tooltip: 'Refresh statistics',
                onPressed: provider.loading ? null : provider.loadData,
                icon: provider.loading
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.refresh),
              ),
            ],
          ),
          if (provider.error != null) ...[
            const SizedBox(height: 12),
            Card(
              color: Theme.of(context).colorScheme.errorContainer,
              child: ListTile(
                leading: const Icon(Icons.error_outline),
                title: const Text('Unable to refresh statistics'),
                subtitle: Text(provider.error!),
                trailing: TextButton(
                  onPressed: provider.loading ? null : provider.loadData,
                  child: const Text('Retry'),
                ),
              ),
            ),
          ],
          const SizedBox(height: 16),
          Wrap(
            spacing: 16,
            runSpacing: 16,
            children: [
              SizedBox(
                width: 250,
                child: MetricCard(
                  label: 'Detected objects',
                  value: stats.totalDetectedObjects.toString(),
                  icon: Icons.visibility_outlined,
                  color: Colors.cyan,
                ),
              ),
              SizedBox(
                width: 250,
                child: MetricCard(
                  label: 'People',
                  value: stats.peopleDetected.toString(),
                  icon: Icons.person_outline,
                  color: Colors.blue,
                ),
              ),
              SizedBox(
                width: 250,
                child: MetricCard(
                  label: 'Vehicles',
                  value: stats.vehiclesDetected.toString(),
                  icon: Icons.directions_car_outlined,
                  color: Colors.amber,
                ),
              ),
              SizedBox(
                width: 250,
                child: MetricCard(
                  label: 'Alerts',
                  value: stats.totalAlerts.toString(),
                  icon: Icons.warning_amber_rounded,
                  color: Colors.red,
                ),
              ),
            ],
          ),
          const SizedBox(height: 20),
          Wrap(
            spacing: 16,
            runSpacing: 16,
            crossAxisAlignment: WrapCrossAlignment.start,
            children: [
              SizedBox(
                width: 430,
                child: _BreakdownCard(
                  title: 'Events by object',
                  emptyMessage: 'No object events have been recorded.',
                  entries: sortedObjects,
                  maxCount: maxObjectCount,
                  color: Colors.cyan,
                ),
              ),
              SizedBox(
                width: 430,
                child: _BreakdownCard(
                  title: 'Events by camera',
                  emptyMessage: 'No camera events have been recorded.',
                  entries: sortedCameras,
                  maxCount: maxCameraCount,
                  color: Colors.purple,
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Event types',
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                  const SizedBox(height: 14),
                  _EventTypeRow(
                    label: 'Entries',
                    count: enterCount,
                    icon: Icons.login,
                    color: Colors.green,
                  ),
                  const SizedBox(height: 10),
                  _EventTypeRow(
                    label: 'Exits',
                    count: exitCount,
                    icon: Icons.logout,
                    color: Colors.orange,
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

class _BreakdownCard extends StatelessWidget {
  final String title;
  final String emptyMessage;
  final List<MapEntry<String, int>> entries;
  final int maxCount;
  final Color color;

  const _BreakdownCard({
    required this.title,
    required this.emptyMessage,
    required this.entries,
    required this.maxCount,
    required this.color,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 16),
            if (entries.isEmpty)
              Text(emptyMessage)
            else
              ...entries.map(
                (entry) => Padding(
                  padding: const EdgeInsets.only(bottom: 14),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(child: Text(entry.key)),
                          Text(entry.value.toString()),
                        ],
                      ),
                      const SizedBox(height: 6),
                      LinearProgressIndicator(
                        value: entry.value / maxCount,
                        color: color,
                        minHeight: 6,
                        borderRadius: BorderRadius.circular(4),
                      ),
                    ],
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _EventTypeRow extends StatelessWidget {
  final String label;
  final int count;
  final IconData icon;
  final Color color;

  const _EventTypeRow({
    required this.label,
    required this.count,
    required this.icon,
    required this.color,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Icon(icon, color: color),
        const SizedBox(width: 10),
        Expanded(child: Text(label)),
        Text(count.toString(), style: Theme.of(context).textTheme.titleMedium),
      ],
    );
  }
}
