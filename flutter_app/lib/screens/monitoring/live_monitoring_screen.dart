import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../../models/camera.dart';
import '../../providers/dashboard_provider.dart';
import '../../services/api_service.dart';
import '../../widgets/status_chip.dart';

class LiveMonitoringScreen extends StatefulWidget {
  const LiveMonitoringScreen({super.key});

  @override
  State<LiveMonitoringScreen> createState() => _LiveMonitoringScreenState();
}

class _LiveMonitoringScreenState extends State<LiveMonitoringScreen> {
  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _subscription;
  final Map<int, Uint8List> _frames = {};
  final Map<int, List<dynamic>> _detections = {};
  int _columns = 2;
  bool _paused = false;
  String? _socketError;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) context.read<DashboardProvider>().loadData();
    });
    _connectSocket();
  }

  void _connectSocket() {
    try {
      final uri = Uri.parse(
        '${ApiService.baseUrl.replaceFirst('http', 'ws')}/ws/monitoring',
      );
      final channel = WebSocketChannel.connect(uri);
      _channel = channel;
      _subscription = channel.stream.listen(
        (message) {
          if (_paused || message is! String) return;
          try {
            final payload = jsonDecode(message) as Map<String, dynamic>;
            if (payload['type'] != 'frame' || payload['frame'] == null) return;
            final cameraId = payload['camera_id'] as int;
            setState(() {
              _frames[cameraId] = base64Decode(payload['frame'] as String);
              _detections[cameraId] = List<dynamic>.from(
                payload['detections'] as List? ?? const [],
              );
              _socketError = null;
            });
          } on FormatException {
            setState(() => _socketError = 'Received an invalid camera frame.');
          } on TypeError {
            setState(
              () => _socketError = 'Received an incomplete camera frame.',
            );
          }
        },
        onError: (Object error) {
          if (mounted) {
            setState(() => _socketError = 'Live stream disconnected: $error');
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
    }
  }

  @override
  void dispose() {
    _subscription?.cancel();
    _channel?.sink.close();
    super.dispose();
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

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<DashboardProvider>();
    final cameras = provider.cameras;

    return Padding(
      padding: const EdgeInsets.all(18),
      child: Column(
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  'Live Monitoring',
                  style: Theme.of(context).textTheme.headlineMedium,
                ),
              ),
              DropdownButton<int>(
                value: _columns,
                items: const [
                  DropdownMenuItem(value: 1, child: Text('1 view')),
                  DropdownMenuItem(value: 2, child: Text('4 views')),
                  DropdownMenuItem(value: 3, child: Text('9 views')),
                  DropdownMenuItem(value: 4, child: Text('16 views')),
                ],
                onChanged: (value) {
                  if (value != null) setState(() => _columns = value);
                },
              ),
              const SizedBox(width: 8),
              IconButton(
                tooltip: _paused ? 'Resume frames' : 'Pause frames',
                onPressed: () => setState(() => _paused = !_paused),
                icon: Icon(_paused ? Icons.play_arrow : Icons.pause),
              ),
              IconButton(
                tooltip: 'Refresh cameras',
                onPressed: provider.loadData,
                icon: const Icon(Icons.refresh),
              ),
            ],
          ),
          if (_socketError != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Align(
                alignment: Alignment.centerLeft,
                child: Text(
                  _socketError!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ),
            ),
          const SizedBox(height: 12),
          Expanded(
            child: cameras.isEmpty
                ? const Center(
                    child: Text(
                      'No cameras configured. Refresh or add a camera in Camera Management.',
                    ),
                  )
                : GridView.builder(
                    gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                      crossAxisCount: _columns,
                      crossAxisSpacing: 12,
                      mainAxisSpacing: 12,
                      childAspectRatio: 1.5,
                    ),
                    itemCount: cameras.length,
                    itemBuilder: (context, index) {
                      final camera = cameras[index];
                      final frame = _frames[camera.id];
                      final cameraDetections =
                          _detections[camera.id] ?? const [];
                      final connected = camera.status == 'connected';
                      return Card(
                        clipBehavior: Clip.antiAlias,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Container(
                              color: const Color(0xFF0F172A),
                              padding: const EdgeInsets.symmetric(
                                horizontal: 12,
                                vertical: 8,
                              ),
                              child: Row(
                                children: [
                                  Expanded(
                                    child: Text(
                                      camera.name,
                                      style: const TextStyle(
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                  ),
                                  StatusChip(
                                    label: frame != null
                                        ? 'LIVE'
                                        : connected
                                        ? 'CONNECTING'
                                        : 'OFFLINE',
                                    color: frame != null
                                        ? Colors.green
                                        : connected
                                        ? Colors.amber
                                        : Colors.red,
                                  ),
                                  const SizedBox(width: 8),
                                  TextButton(
                                    onPressed: () => _toggleCamera(camera),
                                    child: Text(connected ? 'Stop' : 'Start'),
                                  ),
                                ],
                              ),
                            ),
                            Expanded(
                              child: Stack(
                                fit: StackFit.expand,
                                children: [
                                  Container(
                                    color: const Color(0xFF05080E),
                                    child: frame == null
                                        ? Center(
                                            child: Column(
                                              mainAxisSize: MainAxisSize.min,
                                              children: [
                                                Icon(
                                                  connected
                                                      ? Icons.hourglass_top
                                                      : Icons.videocam_outlined,
                                                  size: 44,
                                                  color: Colors.white38,
                                                ),
                                                const SizedBox(height: 8),
                                                Text(
                                                  connected
                                                      ? 'Waiting for camera frames…'
                                                      : 'Start camera',
                                                ),
                                              ],
                                            ),
                                          )
                                        : Image.memory(
                                            frame,
                                            fit: BoxFit.contain,
                                            gaplessPlayback: true,
                                          ),
                                  ),
                                  if (frame != null)
                                    Positioned(
                                      left: 8,
                                      bottom: 8,
                                      child: Container(
                                        padding: const EdgeInsets.symmetric(
                                          horizontal: 8,
                                          vertical: 5,
                                        ),
                                        decoration: BoxDecoration(
                                          color: Colors.black87,
                                          borderRadius: BorderRadius.circular(
                                            6,
                                          ),
                                        ),
                                        child: Text(
                                          '${cameraDetections.length} objects  ·  ${cameraDetections.map((d) => '#${d['track_id']}').join(' ')}',
                                          style: const TextStyle(fontSize: 11),
                                        ),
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
      ),
    );
  }
}
