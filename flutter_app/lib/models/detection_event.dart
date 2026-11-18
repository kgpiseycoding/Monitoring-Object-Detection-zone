class DetectionEventModel {
  final int id;
  final int cameraId;
  final int zoneId;
  final String cameraName;
  final String zoneName;
  final String objectName;
  final int trackingId;
  final String eventType;
  final double confidence;
  final DateTime timestamp;
  final String snapshotPath;

  const DetectionEventModel({
    required this.id,
    required this.cameraId,
    required this.zoneId,
    required this.cameraName,
    required this.zoneName,
    required this.objectName,
    required this.trackingId,
    required this.eventType,
    required this.confidence,
    required this.timestamp,
    required this.snapshotPath,
  });

  factory DetectionEventModel.fromJson(Map<String, dynamic> json) {
    return DetectionEventModel(
      id: json['id'] as int,
      cameraId: json['camera_id'] as int,
      zoneId: json['zone_id'] as int? ?? 0,
      cameraName: json['camera_name'] ?? 'Camera',
      zoneName: json['zone_name'] ?? 'Zone',
      objectName: json['object_name'] ?? 'person',
      trackingId: json['tracking_id'] as int? ?? 0,
      eventType: json['event_type'] ?? 'ENTER',
      confidence: (json['confidence'] ?? 0.0).toDouble(),
      timestamp: _parseEventTimestamp(json['timestamp']),
      snapshotPath: json['snapshot_path'] ?? '',
    );
  }
}

DateTime _parseEventTimestamp(Object? value) {
  if (value is! String) return DateTime.now();
  final parsed = DateTime.tryParse(value);
  if (parsed == null) return DateTime.now();

  final hasTimezone = RegExp(
    r'(?:Z|[+-]\d{2}:?\d{2})$',
    caseSensitive: false,
  ).hasMatch(value);
  if (hasTimezone) return parsed;

  return DateTime.utc(
    parsed.year,
    parsed.month,
    parsed.day,
    parsed.hour,
    parsed.minute,
    parsed.second,
    parsed.millisecond,
    parsed.microsecond,
  );
}
