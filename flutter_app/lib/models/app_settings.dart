class AppSettingsModel {
  final bool alertNotifications;
  final bool restrictedZoneProtection;
  final double confidenceThreshold;
  final bool telegramConfigured;
  final String telegramChatId;

  const AppSettingsModel({
    this.alertNotifications = true,
    this.restrictedZoneProtection = true,
    this.confidenceThreshold = 0.35,
    this.telegramConfigured = false,
    this.telegramChatId = '',
  });

  factory AppSettingsModel.fromJson(Map<String, dynamic> json) {
    return AppSettingsModel(
      alertNotifications: json['alert_notifications'] as bool? ?? true,
      restrictedZoneProtection:
          json['restricted_zone_protection'] as bool? ?? true,
      confidenceThreshold:
          (json['confidence_threshold'] as num?)?.toDouble() ?? 0.35,
      telegramConfigured: json['telegram_configured'] as bool? ?? false,
      telegramChatId: json['telegram_chat_id'] as String? ?? '',
    );
  }

  Map<String, dynamic> toJson() => {
    'alert_notifications': alertNotifications,
    'restricted_zone_protection': restrictedZoneProtection,
    'confidence_threshold': confidenceThreshold,
    'telegram_configured': telegramConfigured,
    'telegram_chat_id': telegramChatId,
  };
}
