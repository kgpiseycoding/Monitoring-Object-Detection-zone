import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:live_monitoring/models/detection_event.dart';
import 'package:live_monitoring/screens/monitoring/event_panel.dart';

DetectionEventModel _event() => DetectionEventModel(
  id: 12,
  cameraId: 1,
  zoneId: 2,
  cameraName: 'Front camera',
  zoneName: 'Entry',
  objectName: 'person',
  trackingId: 7,
  eventType: 'ENTER',
  confidence: 0.9,
  timestamp: DateTime(2026, 11, 17, 8, 30),
  snapshotPath: '',
);

void main() {
  testWidgets('recent event can be opened from the side panel', (tester) async {
    DetectionEventModel? selectedEvent;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SizedBox(
            width: 360,
            height: 600,
            child: RecentEventsPanel(
              events: [_event()],
              socketError: null,
              onRefresh: () {},
              onEventTap: (event) => selectedEvent = event,
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('person ENTER'));

    expect(selectedEvent?.id, 12);
  });

  testWidgets('event detail shows a fallback when no image was captured', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(body: EventDetailsDialog(event: _event())),
      ),
    );
    await tester.pumpAndSettle();

    expect(
      find.text('No captured image available for this event'),
      findsOneWidget,
    );
    expect(find.text('Front camera'), findsOneWidget);
    expect(find.text('90%'), findsOneWidget);
  });
}
