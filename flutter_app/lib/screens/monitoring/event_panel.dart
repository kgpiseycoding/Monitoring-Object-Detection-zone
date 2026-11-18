import 'package:flutter/material.dart';

import '../../models/detection_event.dart';
import '../../services/api_service.dart';

class RecentEventsPanel extends StatelessWidget {
  final List<DetectionEventModel> events;
  final String? socketError;
  final VoidCallback onRefresh;
  final ValueChanged<DetectionEventModel> onEventTap;

  const RecentEventsPanel({
    super.key,
    required this.events,
    required this.socketError,
    required this.onRefresh,
    required this.onEventTap,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 8, 8, 8),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    'Detection Events',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                ),
                IconButton(
                  tooltip: 'Refresh events',
                  onPressed: onRefresh,
                  icon: const Icon(Icons.refresh),
                ),
              ],
            ),
          ),
          if (socketError != null)
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14),
              child: Text(
                socketError!,
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
            ),
          Expanded(
            child: events.isEmpty
                ? const Center(child: Text('No detection events yet.'))
                : ListView.separated(
                    itemCount: events.length,
                    separatorBuilder: (context, index) =>
                        const Divider(height: 1),
                    itemBuilder: (context, index) {
                      final event = events[index];
                      return ListTile(
                        dense: true,
                        leading: _EventThumbnail(event: event),
                        title: Text(
                          '${event.objectName} ${event.eventType}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        subtitle: Text(
                          '${event.cameraName} · #${event.id} · ${event.timestamp.toLocal().toString().substring(0, 16)}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () => onEventTap(event),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}

class _EventThumbnail extends StatelessWidget {
  final DetectionEventModel event;

  const _EventThumbnail({required this.event});

  @override
  Widget build(BuildContext context) {
    final fallback = Container(
      width: 44,
      height: 44,
      decoration: BoxDecoration(
        color: const Color(0xFF1F2937),
        borderRadius: BorderRadius.circular(6),
      ),
      child: Icon(Icons.image_not_supported_outlined, color: Colors.white54),
    );
    return ClipRRect(
      borderRadius: BorderRadius.circular(6),
      child: Image.network(
        ApiService.eventSnapshotUrl(event.id),
        width: 44,
        height: 44,
        fit: BoxFit.cover,
        errorBuilder: (context, error, stackTrace) => fallback,
      ),
    );
  }
}

class EventDetailsDialog extends StatelessWidget {
  final DetectionEventModel event;

  const EventDetailsDialog({super.key, required this.event});

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text('${event.objectName} ${event.eventType}'),
      content: SizedBox(
        width: 680,
        child: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SizedBox(
                width: double.infinity,
                height: 360,
                child: Image.network(
                  ApiService.eventSnapshotUrl(event.id),
                  fit: BoxFit.contain,
                  loadingBuilder: (context, child, progress) {
                    if (progress == null) return child;
                    return const Center(child: CircularProgressIndicator());
                  },
                  errorBuilder: (context, error, stackTrace) =>
                      const _MissingSnapshot(),
                ),
              ),
              const SizedBox(height: 16),
              _EventDetailRow(label: 'Camera', value: event.cameraName),
              _EventDetailRow(label: 'Zone', value: event.zoneName),
              _EventDetailRow(label: 'Event ID', value: event.id.toString()),
              _EventDetailRow(
                label: 'Time',
                value: event.timestamp.toLocal().toString().substring(0, 19),
              ),
              _EventDetailRow(
                label: 'Confidence',
                value: event.confidence > 0
                    ? '${(event.confidence * 100).round()}%'
                    : 'Not available',
              ),
              _EventDetailRow(
                label: 'Tracking ID',
                value: event.trackingId.toString(),
              ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Close'),
        ),
      ],
    );
  }
}

class _MissingSnapshot extends StatelessWidget {
  const _MissingSnapshot();

  @override
  Widget build(BuildContext context) {
    return Container(
      color: const Color(0xFF0F172A),
      child: const Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.image_not_supported_outlined, size: 40),
            SizedBox(height: 8),
            Text('No captured image available for this event'),
          ],
        ),
      ),
    );
  }
}

class _EventDetailRow extends StatelessWidget {
  final String label;
  final String value;

  const _EventDetailRow({required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 100,
            child: Text(label, style: const TextStyle(color: Colors.white70)),
          ),
          Expanded(child: Text(value)),
        ],
      ),
    );
  }
}
