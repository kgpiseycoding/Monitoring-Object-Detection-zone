import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../../models/camera.dart';
import '../../models/zone.dart';
import '../../providers/dashboard_provider.dart';
import '../../services/api_service.dart';

const _cocoClasses = [
  'person',
  'face',
  'bicycle',
  'car',
  'motorcycle',
  'airplane',
  'bus',
  'train',
  'truck',
  'boat',
  'traffic light',
  'fire hydrant',
  'stop sign',
  'parking meter',
  'bench',
  'bird',
  'cat',
  'dog',
  'horse',
  'sheep',
  'cow',
  'elephant',
  'bear',
  'zebra',
  'giraffe',
  'backpack',
  'umbrella',
  'handbag',
  'tie',
  'suitcase',
  'frisbee',
  'skis',
  'snowboard',
  'sports ball',
  'kite',
  'baseball bat',
  'baseball glove',
  'skateboard',
  'surfboard',
  'tennis racket',
  'bottle',
  'wine glass',
  'cup',
  'fork',
  'knife',
  'spoon',
  'bowl',
  'banana',
  'apple',
  'sandwich',
  'orange',
  'broccoli',
  'carrot',
  'hot dog',
  'pizza',
  'donut',
  'cake',
  'chair',
  'couch',
  'potted plant',
  'bed',
  'dining table',
  'toilet',
  'tv',
  'laptop',
  'mouse',
  'remote',
  'keyboard',
  'cell phone',
  'microwave',
  'oven',
  'toaster',
  'sink',
  'refrigerator',
  'book',
  'clock',
  'vase',
  'scissors',
  'teddy bear',
  'hair drier',
  'toothbrush',
];

const _zonePalette = [
  '#4ADE80',
  '#60A5FA',
  '#F472B6',
  '#FBBF24',
  '#A78BFA',
  '#FB7185',
  '#2DD4BF',
  '#F97316',
];

Color _colorFromHex(String value) {
  final hex = value.replaceFirst('#', '');
  if (hex.length != 6) return const Color(0xFF4ADE80);
  try {
    return Color(int.parse('FF$hex', radix: 16));
  } on FormatException {
    return const Color(0xFF4ADE80);
  }
}

class DetectionZoneScreen extends StatefulWidget {
  const DetectionZoneScreen({super.key});

  @override
  State<DetectionZoneScreen> createState() => _DetectionZoneScreenState();
}

class _DetectionZoneScreenState extends State<DetectionZoneScreen> {
  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _subscription;
  final Map<int, Uint8List> _frames = {};
  final ValueNotifier<Uint8List?> _selectedFrame = ValueNotifier(null);
  int? _selectedCameraId;
  String? _drawingType;
  final List<Offset> _draftPoints = [];
  Offset? _dragStart;
  Offset? _dragEnd;
  bool _connectingSocket = false;
  String? _socketError;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      context.read<DashboardProvider>().loadData();
      _connectSocket();
    });
  }

  void _connectSocket() {
    if (_connectingSocket) return;
    _connectingSocket = true;
    try {
      final uri = Uri.parse(
        '${ApiService.baseUrl.replaceFirst('http', 'ws')}/ws/monitoring',
      );
      final channel = WebSocketChannel.connect(uri);
      _channel = channel;
      _subscription = channel.stream.listen(
        (message) {
          if (message is! String || !mounted) return;
          try {
            final payload = jsonDecode(message) as Map<String, dynamic>;
            if (payload['type'] != 'frame' || payload['frame'] == null) return;
            final cameraId = payload['camera_id'] as int;
            final frame = base64Decode(payload['frame'] as String);
            _frames[cameraId] = frame;
            if (cameraId == _selectedCameraId) {
              _selectedFrame.value = frame;
              if (_socketError != null && mounted) {
                setState(() => _socketError = null);
              }
            }
          } on FormatException {
            if (mounted) setState(() => _socketError = 'Invalid camera frame.');
          } on TypeError {
            if (mounted) {
              setState(() => _socketError = 'Incomplete camera frame.');
            }
          }
        },
        onError: (Object error) {
          if (mounted) {
            setState(() => _socketError = 'Live stream error: $error');
          }
        },
        onDone: () {
          if (mounted) {
            setState(() => _socketError = 'Live stream disconnected.');
          }
        },
      );
    } on Exception catch (error) {
      _socketError = 'Could not connect to live stream: $error';
    } finally {
      _connectingSocket = false;
    }
  }

  @override
  void dispose() {
    _subscription?.cancel();
    _channel?.sink.close();
    _selectedFrame.dispose();
    super.dispose();
  }

  Offset _normalizedPoint(Offset point, Size size) {
    return Offset(
      (point.dx / size.width).clamp(0.0, 1.0),
      (point.dy / size.height).clamp(0.0, 1.0),
    );
  }

  void _beginDrawing(String type) {
    if (_selectedCameraId == null || _selectedFrame.value == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Start the camera before drawing a zone.'),
        ),
      );
      return;
    }
    setState(() {
      _drawingType = type;
      _draftPoints.clear();
      _dragStart = null;
      _dragEnd = null;
    });
  }

  Future<void> _saveDraftZone() async {
    final cameraId = _selectedCameraId;
    final type = _drawingType;
    if (cameraId == null || type == null) return;

    List<double> coordinates;
    if (type == 'rectangle') {
      final start = _dragStart;
      final end = _dragEnd;
      if (start == null ||
          end == null ||
          (end.dx - start.dx).abs() < 0.01 ||
          (end.dy - start.dy).abs() < 0.01) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Drag a rectangle over the camera view.'),
          ),
        );
        return;
      }
      coordinates = [
        start.dx < end.dx ? start.dx : end.dx,
        start.dy < end.dy ? start.dy : end.dy,
        start.dx > end.dx ? start.dx : end.dx,
        start.dy > end.dy ? start.dy : end.dy,
      ];
    } else {
      if (_draftPoints.length < 3) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Add at least 3 polygon points.')),
        );
        return;
      }
      coordinates = [
        for (final point in _draftPoints) ...[point.dx, point.dy],
      ];
    }

    final settings = await showDialog<_ZoneSettings>(
      context: context,
      builder: (_) => const _ZoneSettingsDialog(),
    );
    if (settings == null || !mounted) return;

    try {
      final existingColors = context
          .read<DashboardProvider>()
          .zones
          .where((zone) => zone.cameraId == cameraId)
          .map((zone) => zone.color.toUpperCase())
          .toSet();
      final availableColor = _zonePalette.firstWhere(
        (color) => !existingColors.contains(color),
        orElse: () => _zonePalette[existingColors.length % _zonePalette.length],
      );
      await context.read<DashboardProvider>().addZone(
        cameraId: cameraId,
        name: settings.name,
        type: type,
        coordinates: coordinates,
        color: availableColor,
        selectedCategories: settings.selectedCategories,
        telegramEnabled: settings.telegramEnabled,
      );
      if (!mounted) return;
      setState(() {
        _drawingType = null;
        _draftPoints.clear();
        _dragStart = null;
        _dragEnd = null;
      });
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Could not save zone: $error')));
    }
  }

  Future<void> _editZone(ZoneModel zone) async {
    final settings = await showDialog<_ZoneSettings>(
      context: context,
      builder: (_) => _ZoneSettingsDialog(zone: zone),
    );
    if (settings == null || !mounted) return;
    try {
      await context.read<DashboardProvider>().updateZone(
        ZoneModel(
          id: zone.id,
          cameraId: zone.cameraId,
          name: settings.name,
          type: zone.type,
          color: zone.color,
          enabled: zone.enabled,
          telegramEnabled: settings.telegramEnabled,
          coordinates: zone.coordinates,
          selectedCategories: settings.selectedCategories,
        ),
      );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text('Could not update zone: $error')));
    }
  }

  Future<void> _deleteZone(ZoneModel zone) async {
    try {
      await context.read<DashboardProvider>().removeZone(zone.id);
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text('Could not delete zone: $error')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<DashboardProvider>();
    final cameras = provider.cameras;
    final zones = provider.zones;
    if (!cameras.any((camera) => camera.id == _selectedCameraId)) {
      final connectedCameras = cameras
          .where((camera) => camera.status == 'connected')
          .toList();
      _selectedCameraId = connectedCameras.isNotEmpty
          ? connectedCameras.first.id
          : cameras.isEmpty
          ? null
          : cameras.first.id;
      final selectedId = _selectedCameraId;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && _selectedCameraId == selectedId) {
          _selectedFrame.value = selectedId == null
              ? null
              : _frames[selectedId];
        }
      });
    }
    final selectedCamera = cameras
        .where((camera) => camera.id == _selectedCameraId)
        .firstOrNull;
    final cameraZones = zones
        .where((zone) => zone.cameraId == _selectedCameraId)
        .toList();

    return Padding(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Detection Zones',
            style: Theme.of(context).textTheme.headlineMedium,
          ),
          const SizedBox(height: 8),
          const Text(
            'Draw a region on the live image, then choose which objects should '
            'trigger events inside it.',
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              SizedBox(
                width: 220,
                child: DropdownButtonFormField<int>(
                  initialValue: selectedCamera?.id,
                  decoration: const InputDecoration(
                    labelText: 'Camera',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                  items: cameras
                      .map(
                        (camera) => DropdownMenuItem(
                          value: camera.id,
                          child: Text(camera.name),
                        ),
                      )
                      .toList(),
                  onChanged: (id) {
                    setState(() {
                      _selectedCameraId = id;
                      _drawingType = null;
                      _draftPoints.clear();
                    });
                    _selectedFrame.value = id == null ? null : _frames[id];
                  },
                ),
              ),
              const SizedBox(width: 12),
              if (selectedCamera != null)
                FilledButton.tonalIcon(
                  onPressed: () => _toggleCamera(selectedCamera),
                  icon: Icon(
                    selectedCamera.status == 'connected'
                        ? Icons.stop_circle_outlined
                        : Icons.videocam_outlined,
                  ),
                  label: Text(
                    selectedCamera.status == 'connected'
                        ? 'Stop camera'
                        : 'Start camera',
                  ),
                ),
              const Spacer(),
              if (_drawingType != null) ...[
                TextButton.icon(
                  onPressed: () => setState(() {
                    _draftPoints.clear();
                    _dragStart = null;
                    _dragEnd = null;
                  }),
                  icon: const Icon(Icons.undo),
                  label: const Text('Clear drawing'),
                ),
                const SizedBox(width: 8),
                FilledButton.icon(
                  onPressed: _saveDraftZone,
                  icon: const Icon(Icons.check),
                  label: const Text('Finish zone'),
                ),
                const SizedBox(width: 8),
                TextButton(
                  onPressed: () => setState(() {
                    _drawingType = null;
                    _draftPoints.clear();
                    _dragStart = null;
                    _dragEnd = null;
                  }),
                  child: const Text('Cancel'),
                ),
              ] else ...[
                OutlinedButton.icon(
                  onPressed: () => _beginDrawing('rectangle'),
                  icon: const Icon(Icons.rectangle_outlined),
                  label: const Text('Draw rectangle'),
                ),
                const SizedBox(width: 8),
                OutlinedButton.icon(
                  onPressed: () => _beginDrawing('polygon'),
                  icon: const Icon(Icons.pentagon_outlined),
                  label: const Text('Draw polygon'),
                ),
              ],
            ],
          ),
          const SizedBox(height: 12),
          Expanded(
            child: LayoutBuilder(
              builder: (context, constraints) {
                final leftWidth = constraints.maxWidth * 0.62;
                return Row(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    SizedBox(
                      width: leftWidth,
                      child: _cameraPreview(cameraZones),
                    ),
                    const SizedBox(width: 16),
                    Expanded(child: _zoneList(cameraZones, cameras)),
                  ],
                );
              },
            ),
          ),
        ],
      ),
    );
  }

  Widget _cameraPreview(List<ZoneModel> zones) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Expanded(
          child: Center(
            child: AspectRatio(
              aspectRatio: 16 / 9,
              child: ClipRRect(
                borderRadius: BorderRadius.circular(10),
                child: ValueListenableBuilder<Uint8List?>(
                  valueListenable: _selectedFrame,
                  builder: (context, frame, _) => ColoredBox(
                    color: const Color(0xFF05080E),
                    child: frame == null
                        ? Center(
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                const Icon(
                                  Icons.videocam_off_outlined,
                                  size: 42,
                                  color: Colors.white54,
                                ),
                                const SizedBox(height: 8),
                                Text(
                                  _socketError ?? 'Start the selected camera to draw a zone.',
                                  textAlign: TextAlign.center,
                                  style: const TextStyle(color: Colors.white70),
                                ),
                              ],
                            ),
                          )
                        : LayoutBuilder(
                            builder: (context, constraints) {
                              final canvasSize = Size(
                                constraints.maxWidth,
                                constraints.maxHeight,
                              );
                              return Stack(
                                fit: StackFit.expand,
                                children: [
                                  Image.memory(
                                    frame,
                                    fit: BoxFit.fill,
                                    gaplessPlayback: true,
                                  ),
                                  CustomPaint(
                                    painter: _SavedZonesPainter(
                                      zones,
                                      _displayZoneColors(zones),
                                    ),
                                    child: const SizedBox.expand(),
                                  ),
                                  if (_drawingType != null)
                                    GestureDetector(
                                      behavior: HitTestBehavior.opaque,
                                      onPanStart: _drawingType == 'rectangle'
                                          ? (details) => setState(() {
                                              final point = _normalizedPoint(
                                                details.localPosition,
                                                canvasSize,
                                              );
                                              _dragStart = point;
                                              _dragEnd = point;
                                            })
                                          : null,
                                      onPanUpdate: _drawingType == 'rectangle'
                                          ? (details) => setState(() {
                                              _dragEnd = _normalizedPoint(
                                                details.localPosition,
                                                canvasSize,
                                              );
                                            })
                                          : null,
                                      onTapUp: _drawingType == 'polygon'
                                          ? (details) => setState(
                                              () => _draftPoints.add(
                                                _normalizedPoint(
                                                  details.localPosition,
                                                  canvasSize,
                                                ),
                                              ),
                                            )
                                          : null,
                                      child: CustomPaint(
                                        painter: _DraftZonePainter(
                                          type: _drawingType!,
                                          polygonPoints: _draftPoints,
                                          rectangleStart: _dragStart,
                                          rectangleEnd: _dragEnd,
                                        ),
                                        child: const SizedBox.expand(),
                                      ),
                                    ),
                                  if (_drawingType != null)
                                    Positioned(
                                      left: 10,
                                      top: 10,
                                      child: DecoratedBox(
                                        decoration: BoxDecoration(
                                          color: Colors.black87,
                                          borderRadius: BorderRadius.circular(
                                            6,
                                          ),
                                        ),
                                        child: Padding(
                                          padding: const EdgeInsets.all(8),
                                          child: Text(
                                            _drawingType == 'rectangle'
                                                ? 'Drag on the image to draw'
                                                : 'Click image points, then finish',
                                            style: const TextStyle(
                                              color: Colors.white,
                                            ),
                                          ),
                                        ),
                                      ),
                                    ),
                                ],
                              );
                            },
                          ),
                  ),
                ),
              ),
            ),
          ),
        ),
        const SizedBox(height: 8),
        ValueListenableBuilder<Uint8List?>(
          valueListenable: _selectedFrame,
          builder: (context, frame, _) => Text(
            frame == null
                ? 'Camera preview unavailable'
                : 'Live camera preview · zones appear on the image',
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ),
      ],
    );
  }

  Widget _zoneList(List<ZoneModel> zones, List<CameraModel> cameras) {
    final zoneColors = _displayZoneColors(zones);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                'Zones (${zones.length})',
                style: Theme.of(context).textTheme.titleLarge,
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        const Row(
          children: [
            Expanded(flex: 2, child: Text('Name')),
            Expanded(child: Text('Shape')),
            Expanded(flex: 2, child: Text('Objects to catch')),
            SizedBox(
              width: 124,
              child: Text('Telegram / actions', textAlign: TextAlign.right),
            ),
          ],
        ),
        const Divider(),
        Expanded(
          child: zones.isEmpty
              ? const Center(
                  child: Text('No zones for this camera. Draw one to start.'),
                )
              : ListView.separated(
                  itemCount: zones.length,
                  separatorBuilder: (_, _) => const Divider(height: 1),
                  itemBuilder: (context, index) {
                    final zone = zones[index];
                    final objectSummary = zone.selectedCategories.isEmpty
                        ? 'All classes'
                        : zone.selectedCategories.join(', ');
                    return Padding(
                      padding: const EdgeInsets.symmetric(vertical: 4),
                      child: Row(
                        children: [
                          Container(
                            width: 14,
                            height: 14,
                            margin: const EdgeInsets.only(right: 8),
                            decoration: BoxDecoration(
                              color: zoneColors[zone.id],
                              shape: BoxShape.circle,
                              border: Border.all(
                                color: Colors.white.withAlpha(160),
                              ),
                            ),
                          ),
                          Expanded(
                            flex: 2,
                            child: Text(
                              zone.name,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                          Expanded(child: Text(zone.type)),
                          Expanded(
                            flex: 2,
                            child: Text(
                              objectSummary,
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                          SizedBox(
                            width: 124,
                            child: Row(
                              mainAxisAlignment: MainAxisAlignment.end,
                              children: [
                                Icon(
                                  zone.telegramEnabled
                                      ? Icons.send
                                      : Icons.send_outlined,
                                  size: 15,
                                  color: zone.telegramEnabled
                                      ? Theme.of(context).colorScheme.primary
                                      : Theme.of(context)
                                            .colorScheme
                                            .onSurfaceVariant,
                                ),
                                IconButton(
                                  tooltip: 'Choose caught objects',
                                  onPressed: () => _editZone(zone),
                                  icon: const Icon(Icons.tune, size: 18),
                                ),
                                IconButton(
                                  tooltip: 'Delete zone',
                                  onPressed: () => _deleteZone(zone),
                                  icon: const Icon(
                                    Icons.delete_outline,
                                    size: 18,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }

  Future<void> _toggleCamera(CameraModel camera) async {
    try {
      await context.read<DashboardProvider>().toggleCamera(
        camera.id,
        connect: camera.status != 'connected',
      );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Camera operation failed: $error')),
      );
    }
  }

  Map<int, Color> _displayZoneColors(List<ZoneModel> zones) {
    final usedColors = <int>{};
    final result = <int, Color>{};

    for (final zone in zones) {
      final savedColor = _colorFromHex(zone.color);
      var selectedColor = savedColor;
      if (usedColors.contains(savedColor.toARGB32())) {
        selectedColor = _zonePalette
            .map(_colorFromHex)
            .firstWhere(
              (color) => !usedColors.contains(color.toARGB32()),
              orElse: () => savedColor,
            );
      }
      usedColors.add(selectedColor.toARGB32());
      result[zone.id] = selectedColor;
    }

    return result;
  }
}

class _SavedZonesPainter extends CustomPainter {
  const _SavedZonesPainter(this.zones, this.colors);

  final List<ZoneModel> zones;
  final Map<int, Color> colors;

  @override
  void paint(Canvas canvas, Size size) {
    for (final zone in zones) {
      final points = _zonePoints(zone);
      if (points.length < 3) continue;

      final color = zone.enabled
          ? colors[zone.id] ?? const Color(0xFF4ADE80)
          : Colors.white54;
      final path = Path()
        ..moveTo(points.first.dx * size.width, points.first.dy * size.height);
      for (final point in points.skip(1)) {
        path.lineTo(point.dx * size.width, point.dy * size.height);
      }
      path.close();

      canvas.drawPath(
        path,
        Paint()
          ..color = color.withAlpha(zone.enabled ? 55 : 18)
          ..style = PaintingStyle.fill,
      );
      canvas.drawPath(
        path,
        Paint()
          ..color = color
          ..strokeWidth = 3
          ..style = PaintingStyle.stroke,
      );

      final textPainter = TextPainter(
        text: TextSpan(
          text: zone.name,
          style: const TextStyle(
            color: Colors.white,
            fontSize: 12,
            fontWeight: FontWeight.w700,
            shadows: [Shadow(color: Colors.black87, blurRadius: 4)],
          ),
        ),
        textDirection: TextDirection.ltr,
        maxLines: 1,
        ellipsis: '…',
      )..layout(maxWidth: size.width * 0.4);
      final labelPosition = Offset(
        (points.first.dx * size.width).clamp(
          0.0,
          (size.width - textPainter.width).clamp(0.0, size.width),
        ),
        (points.first.dy * size.height).clamp(
          0.0,
          (size.height - textPainter.height).clamp(0.0, size.height),
        ),
      );
      final background = RRect.fromRectAndRadius(
        Rect.fromLTWH(
          labelPosition.dx - 3,
          labelPosition.dy - 2,
          textPainter.width + 6,
          textPainter.height + 4,
        ),
        const Radius.circular(3),
      );
      canvas.drawRRect(background, Paint()..color = color.withAlpha(210));
      textPainter.paint(canvas, labelPosition);
    }
  }

  List<Offset> _zonePoints(ZoneModel zone) {
    final coordinates = zone.coordinates;
    if (zone.type == 'rectangle' && coordinates.length == 4) {
      final left = coordinates[0];
      final top = coordinates[1];
      final right = coordinates[2];
      final bottom = coordinates[3];
      return [
        Offset(left, top),
        Offset(right, top),
        Offset(right, bottom),
        Offset(left, bottom),
      ];
    }
    if (zone.type == 'polygon' &&
        coordinates.length >= 6 &&
        coordinates.length.isEven) {
      return [
        for (var index = 0; index < coordinates.length; index += 2)
          Offset(coordinates[index], coordinates[index + 1]),
      ];
    }
    return const [];
  }

  @override
  bool shouldRepaint(covariant _SavedZonesPainter oldDelegate) {
    return oldDelegate.zones != zones || oldDelegate.colors != colors;
  }
}

class _DraftZonePainter extends CustomPainter {
  const _DraftZonePainter({
    required this.type,
    required this.polygonPoints,
    required this.rectangleStart,
    required this.rectangleEnd,
  });

  final String type;
  final List<Offset> polygonPoints;
  final Offset? rectangleStart;
  final Offset? rectangleEnd;

  @override
  void paint(Canvas canvas, Size size) {
    final outline = Paint()
      ..color = const Color(0xFF4ADE80)
      ..strokeWidth = 3
      ..style = PaintingStyle.stroke;
    final fill = Paint()
      ..color = const Color(0x554ADE80)
      ..style = PaintingStyle.fill;

    if (type == 'rectangle' && rectangleStart != null && rectangleEnd != null) {
      final rect = Rect.fromPoints(
        Offset(
          rectangleStart!.dx * size.width,
          rectangleStart!.dy * size.height,
        ),
        Offset(rectangleEnd!.dx * size.width, rectangleEnd!.dy * size.height),
      );
      canvas.drawRect(rect, fill);
      canvas.drawRect(rect, outline);
      return;
    }

    if (polygonPoints.isEmpty) return;
    final points = polygonPoints
        .map((point) => Offset(point.dx * size.width, point.dy * size.height))
        .toList();
    final path = Path()..moveTo(points.first.dx, points.first.dy);
    for (final point in points.skip(1)) {
      path.lineTo(point.dx, point.dy);
    }
    if (points.length >= 3) {
      final closed = Path.from(path)..close();
      canvas.drawPath(closed, fill);
    }
    canvas.drawPath(path, outline);
    for (final point in points) {
      canvas.drawCircle(point, 5, Paint()..color = const Color(0xFF4ADE80));
    }
  }

  @override
  bool shouldRepaint(covariant _DraftZonePainter oldDelegate) => true;
}

class _ZoneSettings {
  const _ZoneSettings({
    required this.name,
    required this.selectedCategories,
    required this.telegramEnabled,
  });

  final String name;
  final List<String> selectedCategories;
  final bool telegramEnabled;
}

class _ZoneSettingsDialog extends StatefulWidget {
  const _ZoneSettingsDialog({this.zone});

  final ZoneModel? zone;

  @override
  State<_ZoneSettingsDialog> createState() => _ZoneSettingsDialogState();
}

class _ZoneSettingsDialogState extends State<_ZoneSettingsDialog> {
  late final TextEditingController _nameController;
  late final TextEditingController _customClassController;
  late bool _allClasses;
  late bool _telegramEnabled;
  late final Set<String> _selectedCategories;
  late final Set<String> _customCategories;
  String? _error;

  @override
  void initState() {
    super.initState();
    _nameController = TextEditingController(text: widget.zone?.name ?? '');
    _customClassController = TextEditingController();
    _allClasses =
        widget.zone == null || widget.zone!.selectedCategories.isEmpty;
    _telegramEnabled = widget.zone?.telegramEnabled ?? false;
    _selectedCategories = widget.zone == null
        ? <String>{}
        : widget.zone!.selectedCategories.toSet();
    _customCategories = _selectedCategories
        .where((category) => !_cocoClasses.contains(category))
        .toSet();
  }

  @override
  void dispose() {
    _nameController.dispose();
    _customClassController.dispose();
    super.dispose();
  }

  String _normalizeCategory(String value) {
    final normalized = value.trim();
    return normalized.replaceAll(RegExp(r'\s+'), ' ');
  }

  void _toggleClass(String category) {
    setState(() {
      if (_allClasses) {
        _allClasses = false;
        _selectedCategories
          ..clear()
          ..addAll(_cocoClasses)
          ..remove(category);
      } else if (_selectedCategories.contains(category)) {
        _selectedCategories.remove(category);
      } else {
        _selectedCategories.add(category);
        if (_selectedCategories.length == _cocoClasses.length) {
          _allClasses = true;
          _selectedCategories.clear();
        }
      }
    });
  }

  void _addCustomClass() {
    final rawValue = _normalizeCategory(_customClassController.text);
    if (rawValue.isEmpty) {
      setState(() => _error = 'Enter a custom object name first.');
      return;
    }

    final normalized = rawValue.toLowerCase();
    final categoryExists = _cocoClasses.any(
      (value) => value.toLowerCase() == normalized,
    );

    if (categoryExists) {
      setState(() => _error = 'This object is already in the default list.');
      return;
    }

    setState(() {
      _error = null;
      _customClassController.clear();
      if (_allClasses) {
        _allClasses = false;
        _selectedCategories.clear();
      }
      _selectedCategories.add(rawValue);
      _customCategories.add(rawValue);
    });
  }

  void _removeCustomClass(String category) {
    setState(() {
      _selectedCategories.remove(category);
      _customCategories.remove(category);
      _error = null;
    });
  }

  void _save() {
    final name = _nameController.text.trim();
    if (name.isEmpty) {
      setState(() => _error = 'Enter a zone name.');
      return;
    }
    if (!_allClasses && _selectedCategories.isEmpty) {
      setState(() => _error = 'Select at least one object class.');
      return;
    }
    final selectedCategories = _allClasses
        ? <String>[]
        : (_selectedCategories.toList()..sort());
    final telegramEnabled = _telegramEnabled;
    Navigator.of(context).pop(
      _ZoneSettings(
        name: name,
        selectedCategories: selectedCategories,
        telegramEnabled: telegramEnabled,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(
        widget.zone == null ? 'Name zone and choose objects' : 'Zone objects',
      ),
      content: SizedBox(
        width: 620,
        height: 480,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(
              controller: _nameController,
              decoration: const InputDecoration(
                labelText: 'Zone name',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 12),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: _allClasses,
              title: const Text('Catch all object classes'),
              subtitle: const Text('80 YOLO classes plus detected faces'),
              controlAffinity: ListTileControlAffinity.leading,
              onChanged: (selected) {
                setState(() {
                  _allClasses = selected ?? false;
                  if (_allClasses) _selectedCategories.clear();
                });
              },
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: _telegramEnabled,
              title: const Text('Send detection photos to Telegram'),
              subtitle: const Text(
                'Sends a cropped image when a selected object enters this zone.',
              ),
              controlAffinity: ListTileControlAffinity.leading,
              onChanged: (selected) {
                setState(() => _telegramEnabled = selected ?? false);
              },
            ),
            const Divider(),
            Text(
              _allClasses
                  ? 'All classes are selected. Uncheck above to choose specific objects.'
                  : 'Check the objects this zone should catch:',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 8),
            Expanded(
              child: IgnorePointer(
                ignoring: _allClasses,
                child: Opacity(
                  opacity: _allClasses ? 0.45 : 1,
                  child: SingleChildScrollView(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Expanded(
                              child: TextField(
                                controller: _customClassController,
                                decoration: const InputDecoration(
                                  labelText: 'Add custom object',
                                  hintText: 'e.g. gate, forklift, intruder',
                                  border: OutlineInputBorder(),
                                ),
                                onSubmitted: (_) => _addCustomClass(),
                              ),
                            ),
                            const SizedBox(width: 8),
                            FilledButton.icon(
                              onPressed: _addCustomClass,
                              icon: const Icon(Icons.add),
                              label: const Text('Add'),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        Wrap(
                          spacing: 8,
                          runSpacing: 4,
                          children: [
                            for (final category in _cocoClasses)
                              FilterChip(
                                label: Text(category),
                                selected:
                                    _allClasses ||
                                    _selectedCategories.contains(category),
                                onSelected: (_) => _toggleClass(category),
                              ),
                            if (_customCategories.isNotEmpty) ...[
                              for (final category in (_customCategories.toList()..sort()))
                                InputChip(
                                  label: Text(category),
                                  selected: _selectedCategories.contains(category),
                                  onSelected: (_) => _toggleClass(category),
                                  onDeleted: () => _removeCustomClass(category),
                                ),
                            ],
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  _error!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Cancel'),
        ),
        FilledButton(onPressed: _save, child: const Text('Save zone')),
      ],
    );
  }
}
