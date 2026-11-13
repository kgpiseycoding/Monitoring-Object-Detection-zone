class CameraModel {
  final int id;
  final String name;
  final String sourceUrl;
  final String cameraType;
  final String status;
  final DateTime createdAt;

  const CameraModel({
    required this.id,
    required this.name,
    required this.sourceUrl,
    required this.cameraType,
    required this.status,
    required this.createdAt,
  });

  factory CameraModel.fromJson(Map<String, dynamic> json) {
    return CameraModel(
      id: json['id'] as int,
      name: json['name'] as String,
      sourceUrl: json['source_url'] ?? '',
      cameraType: json['camera_type'] ?? 'rtsp',
      status: json['status'] ?? 'disconnected',
      createdAt: DateTime.tryParse(json['created_at'] ?? '') ?? DateTime.now(),
    );
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'name': name,
    'source_url': sourceUrl,
    'camera_type': cameraType,
    'status': status,
    'created_at': createdAt.toIso8601String(),
  };
}
