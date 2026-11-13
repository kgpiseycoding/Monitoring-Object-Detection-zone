class ZoneModel {
  final int id;
  final int cameraId;
  final String name;
  final String type;
  final String color;
  final bool enabled;
  final bool telegramEnabled;
  final List<double> coordinates;
  final List<String> selectedCategories;

  const ZoneModel({
    required this.id,
    required this.cameraId,
    required this.name,
    required this.type,
    required this.color,
    required this.enabled,
    required this.telegramEnabled,
    required this.coordinates,
    required this.selectedCategories,
  });

  factory ZoneModel.fromJson(Map<String, dynamic> json) {
    final coords = <double>[];
    if (json['coordinates'] is List) {
      for (final value in json['coordinates']) {
        if (value is num) {
          coords.add(value.toDouble());
        }
      }
    }

    final enabledValue = json['enabled'];
    final bool enabled = switch (enabledValue) {
      bool value => value,
      int value => value != 0,
      String value => value.toLowerCase() == 'true',
      _ => true,
    };
    final telegramEnabledValue = json['telegram_enabled'];
    final bool telegramEnabled = switch (telegramEnabledValue) {
      bool value => value,
      int value => value != 0,
      String value => value.toLowerCase() == 'true',
      _ => false,
    };

    return ZoneModel(
      id: json['id'] as int,
      cameraId: json['camera_id'] as int,
      name: json['name'] as String,
      type: json['zone_type'] ?? 'rectangle',
      color: json['color'] ?? '#4ADE80',
      enabled: enabled,
      telegramEnabled: telegramEnabled,
      coordinates: coords,
      selectedCategories: List<String>.from(
        json['selected_categories'] ?? ['person', 'vehicle'],
      ),
    );
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'camera_id': cameraId,
    'name': name,
    'zone_type': type,
    'color': color,
    'enabled': enabled,
    'telegram_enabled': telegramEnabled,
    'coordinates': coordinates,
    'selected_categories': selectedCategories,
  };
}
