import 'package:flutter_test/flutter_test.dart';
import 'package:live_monitoring/models/detection_event.dart';

void main() {
  test('interprets timezone-less backend event timestamps as UTC', () {
    final event = DetectionEventModel.fromJson({
      'id': 42,
      'camera_id': 1,
      'timestamp': '2026-11-17T02:29:02.143763',
    });

    expect(event.timestamp.isUtc, isTrue);
    expect(event.timestamp.hour, 2);
    expect(event.timestamp.minute, 29);
  });

  test('preserves explicit timestamp timezone information', () {
    final event = DetectionEventModel.fromJson({
      'id': 43,
      'camera_id': 1,
      'timestamp': '2026-11-17T02:29:02Z',
    });

    expect(event.timestamp.isUtc, isTrue);
    expect(event.timestamp.hour, 2);
    expect(event.timestamp.minute, 29);
  });
}
