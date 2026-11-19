import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../providers/dashboard_provider.dart';
import '../../services/api_service.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  double? _thresholdDraft;
  late final TextEditingController _apiController;
  late final TextEditingController _telegramTokenController;
  late final TextEditingController _telegramChatController;
  final FocusNode _telegramChatFocus = FocusNode();
  String? _syncedTelegramChatId;
  bool _savingApi = false;
  bool _savingTelegram = false;

  @override
  void initState() {
    super.initState();
    _apiController = TextEditingController(text: ApiService.baseUrl);
    _telegramTokenController = TextEditingController();
    _telegramChatController = TextEditingController();
  }

  @override
  void dispose() {
    _apiController.dispose();
    _telegramTokenController.dispose();
    _telegramChatController.dispose();
    _telegramChatFocus.dispose();
    super.dispose();
  }

  Future<void> _save(Map<String, dynamic> changes, String settingName) async {
    try {
      await context.read<DashboardProvider>().updateAppSettings(changes);
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not update $settingName: $error')),
      );
    }
  }

  Future<void> _saveApiUrl() async {
    setState(() => _savingApi = true);
    try {
      final provider = context.read<DashboardProvider>();
      await ApiService.updateBaseUrl(_apiController.text);
      if (!mounted) return;
      await provider.loadData();
      if (provider.error != null) {
        throw Exception(
          'Backend URL was saved, but dashboard data could not be loaded: '
          '${provider.error}',
        );
      }
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('Backend API URL saved.')));
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not update backend API URL: $error')),
      );
    } finally {
      if (mounted) setState(() => _savingApi = false);
    }
  }

  Future<void> _saveTelegramSettings() async {
    final token = _telegramTokenController.text.trim();
    final chatId = _telegramChatController.text.trim();
    if (token.isNotEmpty && chatId.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Enter a Telegram chat ID too.')),
      );
      return;
    }

    setState(() => _savingTelegram = true);
    try {
      final changes = <String, dynamic>{'telegram_chat_id': chatId};
      if (token.isNotEmpty) changes['telegram_bot_token'] = token;
      await context.read<DashboardProvider>().updateAppSettings(changes);
      if (!mounted) return;
      _telegramTokenController.clear();
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('Telegram settings saved.')));
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not save Telegram settings: $error')),
      );
    } finally {
      if (mounted) setState(() => _savingTelegram = false);
    }
  }

  Future<void> _clearTelegramSettings() async {
    setState(() => _savingTelegram = true);
    try {
      await context.read<DashboardProvider>().updateAppSettings({
        'telegram_clear': true,
      });
      if (!mounted) return;
      _telegramChatController.clear();
      _telegramTokenController.clear();
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Telegram credentials removed.')),
      );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Could not remove Telegram credentials: $error'),
        ),
      );
    } finally {
      if (mounted) setState(() => _savingTelegram = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<DashboardProvider>();
    final settings = provider.appSettings;
    final threshold = _thresholdDraft ?? settings.confidenceThreshold;
    if (_syncedTelegramChatId != settings.telegramChatId) {
      _syncedTelegramChatId = settings.telegramChatId;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted || _telegramChatFocus.hasFocus) return;
        _telegramChatController.value = TextEditingValue(
          text: settings.telegramChatId,
          selection: TextSelection.collapsed(
            offset: settings.telegramChatId.length,
          ),
        );
      });
    }

    return Padding(
      padding: const EdgeInsets.all(20),
      child: ListView(
        children: [
          Text('Settings', style: Theme.of(context).textTheme.headlineMedium),
          const SizedBox(height: 16),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Backend API',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Set the server URL used by the dashboard. It is checked before saving.',
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _apiController,
                    keyboardType: TextInputType.url,
                    decoration: const InputDecoration(
                      labelText: 'Default API URL',
                      hintText: 'http://127.0.0.1:8000',
                    ),
                    onSubmitted: (_) => _saveApiUrl(),
                  ),
                  const SizedBox(height: 8),
                  Align(
                    alignment: Alignment.centerRight,
                    child: FilledButton(
                      onPressed: _savingApi ? null : _saveApiUrl,
                      child: _savingApi
                          ? const SizedBox(
                              width: 18,
                              height: 18,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Text('Save API URL'),
                    ),
                  ),
                ],
              ),
            ),
          ),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Telegram',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 8),
                  Text(
                    settings.telegramConfigured
                        ? 'Bot credentials are configured. The token is hidden.'
                        : 'Not configured. Add a bot token and destination chat ID.',
                  ),
                  const SizedBox(height: 4),
                  const Text(
                    'Enable Telegram for each desired zone in Detection Zones.',
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _telegramTokenController,
                    obscureText: true,
                    decoration: const InputDecoration(
                      labelText: 'Telegram bot token',
                      hintText: 'Leave blank to keep the current token',
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _telegramChatController,
                    focusNode: _telegramChatFocus,
                    decoration: const InputDecoration(
                      labelText: 'Telegram chat ID',
                      hintText: 'For example, your group chat ID',
                    ),
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    alignment: WrapAlignment.end,
                    spacing: 8,
                    children: [
                      TextButton(
                        onPressed:
                            _savingTelegram || !settings.telegramConfigured
                            ? null
                            : _clearTelegramSettings,
                        child: const Text('Remove credentials'),
                      ),
                      FilledButton(
                        onPressed: _savingTelegram
                            ? null
                            : _saveTelegramSettings,
                        child: _savingTelegram
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              )
                            : const Text('Save Telegram settings'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          Card(
            child: SwitchListTile(
              secondary: const Icon(Icons.notifications_active),
              title: const Text('Alert notifications'),
              subtitle: const Text(
                'Play a sound when a detection capture is recorded',
              ),
              value: settings.alertNotifications,
              onChanged: (value) =>
                  _save({'alert_notifications': value}, 'alert notifications'),
            ),
          ),
          Card(
            child: SwitchListTile(
              secondary: const Icon(Icons.shield_outlined),
              title: const Text('Restricted zone protection'),
              subtitle: const Text(
                'Create detection events and Telegram alerts for configured zones',
              ),
              value: settings.restrictedZoneProtection,
              onChanged: (value) => _save({
                'restricted_zone_protection': value,
              }, 'restricted zone protection'),
            ),
          ),
          Card(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Icon(Icons.speed),
                      const SizedBox(width: 16),
                      const Expanded(child: Text('Detection threshold')),
                      Text('${(threshold * 100).round()}%'),
                    ],
                  ),
                  Slider(
                    min: 0.05,
                    max: 0.95,
                    divisions: 18,
                    value: threshold.clamp(0.05, 0.95).toDouble(),
                    label: '${(threshold * 100).round()}%',
                    onChanged: (value) =>
                        setState(() => _thresholdDraft = value),
                    onChangeEnd: (value) async {
                      await _save({
                        'confidence_threshold': value,
                      }, 'detection threshold');
                      if (mounted) setState(() => _thresholdDraft = null);
                    },
                  ),
                  const Padding(
                    padding: EdgeInsets.only(left: 40, bottom: 8),
                    child: Text(
                      'Detections below this confidence are ignored by the detector.',
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
