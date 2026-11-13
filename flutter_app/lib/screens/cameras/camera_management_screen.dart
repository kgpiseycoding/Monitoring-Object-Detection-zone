import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../providers/dashboard_provider.dart';

class CameraManagementScreen extends StatelessWidget {
  const CameraManagementScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<DashboardProvider>();
    final cameras = provider.cameras;
    return Padding(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(
                'Camera Management',
                style: Theme.of(context).textTheme.headlineMedium,
              ),
              const Spacer(),
              ElevatedButton.icon(
                onPressed: () {
                  showDialog(
                    context: context,
                    builder: (_) => _AddCameraDialog(
                      onSave: (name, url, type) => provider.addCamera(
                        name: name,
                        sourceUrl: url,
                        cameraType: type,
                      ),
                    ),
                  );
                },
                icon: const Icon(Icons.add),
                label: const Text('Add Camera'),
              ),
            ],
          ),
          const SizedBox(height: 18),
          if (provider.error != null)
            Card(
              color: Theme.of(context).colorScheme.errorContainer,
              child: ListTile(
                leading: const Icon(Icons.error_outline),
                title: const Text('Backend unavailable'),
                subtitle: Text(provider.error!),
                trailing: TextButton(
                  onPressed: provider.loadData,
                  child: const Text('Retry'),
                ),
              ),
            ),
          if (cameras.isEmpty)
            const Expanded(child: Center(child: Text('No cameras configured')))
          else
            Expanded(
              child: ListView.builder(
                itemCount: cameras.length,
                itemBuilder: (context, index) {
                  final camera = cameras[index];
                  final connected = camera.status == 'connected';
                  return Card(
                    child: ListTile(
                      leading: const Icon(Icons.videocam_outlined),
                      title: Text(camera.name),
                      subtitle: Text(
                        '${camera.cameraType} / ${camera.sourceUrl}',
                      ),
                      trailing: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          ElevatedButton(
                            onPressed: () => provider.toggleCamera(
                              camera.id,
                              connect: !connected,
                            ),
                            child: Text(connected ? 'Disconnect' : 'Connect'),
                          ),
                          const SizedBox(width: 10),
                          IconButton(
                            onPressed: () {},
                            icon: const Icon(Icons.edit),
                          ),
                          IconButton(
                            onPressed: () => provider.removeCamera(camera.id),
                            icon: const Icon(Icons.delete_outline),
                          ),
                        ],
                      ),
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

class _AddCameraDialog extends StatefulWidget {
  final Future<void> Function(String name, String url, String type) onSave;

  const _AddCameraDialog({required this.onSave});

  @override
  State<_AddCameraDialog> createState() => _AddCameraDialogState();
}

class _AddCameraDialogState extends State<_AddCameraDialog> {
  final nameController = TextEditingController();
  final urlController = TextEditingController();
  String type = 'rtsp';
  bool saving = false;
  String? error;

  @override
  void dispose() {
    nameController.dispose();
    urlController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Add camera'),
      content: SizedBox(
        width: 420,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: nameController,
              decoration: const InputDecoration(labelText: 'Camera name'),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: urlController,
              decoration: InputDecoration(
                labelText: type == 'usb'
                    ? 'Camera index (usually 0)'
                    : 'Source URL',
                helperText: type == 'usb'
                    ? 'Use 0 for the built-in Mac camera'
                    : null,
              ),
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              initialValue: type,
              items: const [
                DropdownMenuItem(value: 'rtsp', child: Text('RTSP')),
                DropdownMenuItem(value: 'usb', child: Text('USB Webcam')),
                DropdownMenuItem(value: 'file', child: Text('Video File')),
              ],
              onChanged: (value) => setState(() => type = value ?? 'rtsp'),
              decoration: const InputDecoration(labelText: 'Camera type'),
            ),
            if (error != null) ...[
              const SizedBox(height: 12),
              Align(
                alignment: Alignment.centerLeft,
                child: Text(
                  error!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Cancel'),
        ),
        ElevatedButton(
          onPressed: saving
              ? null
              : () async {
                  final name = nameController.text.trim();
                  final source = urlController.text.trim();
                  if (name.isEmpty || source.isEmpty) {
                    setState(() => error = 'Enter a camera name and source.');
                    return;
                  }
                  setState(() {
                    saving = true;
                    error = null;
                  });
                  try {
                    await widget.onSave(name, source, type);
                    if (context.mounted) Navigator.of(context).pop();
                  } catch (exception) {
                    if (context.mounted) {
                      setState(() {
                        error = exception.toString().replaceFirst(
                          'Exception: ',
                          '',
                        );
                        saving = false;
                      });
                    }
                  }
                },
          child: Text(saving ? 'Saving…' : 'Save'),
        ),
      ],
    );
  }
}
