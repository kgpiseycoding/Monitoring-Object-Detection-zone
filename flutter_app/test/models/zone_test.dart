import 'package:flutter_test/flutter_test.dart';
import 'package:live_monitoring/models/zone.dart';

void main() {
  test('telegram setting is parsed and serialized for a zone', () {
    final zone = ZoneModel.fromJson({
      'id': 12,
      'camera_id': 3,
      'name': 'Entrance',
      'zone_type': 'rectangle',
      'color': '#60A5FA',
      'enabled': true,
      'telegram_enabled': true,
      'coordinates': [0.1, 0.2, 0.8, 0.9],
      'selected_categories': ['person', 'dog'],
    });

    expect(zone.telegramEnabled, isTrue);
    expect(zone.toJson()['telegram_enabled'], isTrue);
    expect(
      ZoneModel.fromJson({
        'id': 13,
        'camera_id': 3,
        'name': 'Legacy zone',
        'coordinates': [],
      }).telegramEnabled,
      isFalse,
    );
  });
}
