class AppSettingsModel {
  final bool alertNotifications;
  final bool restrictedZoneProtection;
  final double confidenceThreshold;

  const AppSettingsModel({
    this.alertNotifications = true,
    this.restrictedZoneProtection = true,
    this.confidenceThreshold = 0.35,
  });

  factory AppSettingsModel.fromJson(Map<String, dynamic> json) {
    return AppSettingsModel(
      alertNotifications: json['alert_notifications'] as bool? ?? true,
      restrictedZoneProtection:
          json['restricted_zone_protection'] as bool? ?? true,
      confidenceThreshold:
          (json['confidence_threshold'] as num?)?.toDouble() ?? 0.35,
    );
  }

  Map<String, dynamic> toJson() => {
    'alert_notifications': alertNotifications,
    'restricted_zone_protection': restrictedZoneProtection,
    'confidence_threshold': confidenceThreshold,
  };
}
