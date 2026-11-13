import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../providers/dashboard_provider.dart';
import '../../widgets/metric_card.dart';

class DashboardScreen extends StatelessWidget {
  const DashboardScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<DashboardProvider>();
    final stats = provider.stats;
    return SingleChildScrollView(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: Text('Overview', style: Theme.of(context).textTheme.headlineMedium)),
              ElevatedButton.icon(
                onPressed: () => context.read<DashboardProvider>().loadData(),
                icon: const Icon(Icons.refresh),
                label: const Text('Refresh'),
              ),
            ],
          ),
          const SizedBox(height: 20),
          Wrap(
            spacing: 16,
            runSpacing: 16,
            children: [
              SizedBox(width: 260, child: MetricCard(label: 'Total Cameras', value: stats.totalCameras.toString(), icon: Icons.videocam, color: Colors.green)),
              SizedBox(width: 260, child: MetricCard(label: 'Active Cameras', value: stats.activeCameras.toString(), icon: Icons.online_prediction, color: Colors.blue)),
              SizedBox(width: 260, child: MetricCard(label: 'Disconnected', value: stats.disconnectedCameras.toString(), icon: Icons.link_off, color: Colors.orange)),
              SizedBox(width: 260, child: MetricCard(label: 'Total Alerts', value: stats.totalAlerts.toString(), icon: Icons.warning_amber_rounded, color: Colors.red)),
              SizedBox(width: 260, child: MetricCard(label: 'People Detected', value: stats.peopleDetected.toString(), icon: Icons.person, color: Colors.cyan)),
              SizedBox(width: 260, child: MetricCard(label: 'Vehicles Detected', value: stats.vehiclesDetected.toString(), icon: Icons.directions_car, color: Colors.indigo)),
              SizedBox(width: 260, child: MetricCard(label: 'Detection Zones', value: stats.activeZones.toString(), icon: Icons.crop_free_rounded, color: Colors.purple)),
              SizedBox(width: 260, child: MetricCard(label: 'Today Events', value: stats.todaysEvents.toString(), icon: Icons.calendar_today, color: Colors.amber)),
            ],
          ),
          const SizedBox(height: 24),
          Row(
            children: [
              Expanded(
                child: Card(
                  child: Padding(
                    padding: const EdgeInsets.all(18),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('System Health', style: Theme.of(context).textTheme.titleLarge),
                        const SizedBox(height: 18),
                        LinearProgressIndicator(
                          value: ((stats.activeCameras / (stats.totalCameras == 0 ? 1 : stats.totalCameras)).clamp(0, 1)).toDouble(),
                          minHeight: 10,
                          borderRadius: BorderRadius.circular(10),
                        ),
                        const SizedBox(height: 14),
                        Text('${stats.activeCameras} of ${stats.totalCameras} cameras online', style: Theme.of(context).textTheme.bodyMedium),
                      ],
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Card(
                  child: Padding(
                    padding: const EdgeInsets.all(18),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('Detection Summary', style: Theme.of(context).textTheme.titleLarge),
                        const SizedBox(height: 14),
                        Text('Objects detected: ${stats.totalDetectedObjects}', style: Theme.of(context).textTheme.bodyLarge),
                        const SizedBox(height: 6),
                        Text('Active alerts: ${stats.totalAlerts}', style: Theme.of(context).textTheme.bodyLarge),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 20),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Latest Activity', style: Theme.of(context).textTheme.titleLarge),
                  const SizedBox(height: 14),
                  ...context.watch<DashboardProvider>().events.take(3).map(
                    (event) => Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Row(
                        children: [
                          Icon(event.eventType == 'ENTER' ? Icons.arrow_circle_down : Icons.arrow_circle_up, color: event.eventType == 'ENTER' ? Colors.green : Colors.orange),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text('${event.objectName} ${event.eventType} at ${event.cameraName} (${event.timestamp.toLocal().toString().substring(0, 16)})'),
                          ),
                        ],
                      ),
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
