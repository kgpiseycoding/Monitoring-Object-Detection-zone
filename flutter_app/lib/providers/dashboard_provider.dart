import 'package:flutter/foundation.dart';

import '../models/app_settings.dart';
import '../models/camera.dart';
import '../models/detection_event.dart';
import '../models/statistics.dart';
import '../models/zone.dart';
import '../services/api_service.dart';

class DashboardProvider extends ChangeNotifier {
  final List<CameraModel> _cameras = [];
  final List<ZoneModel> _zones = [];
  final List<DetectionEventModel> _events = [];
  AppSettingsModel _appSettings = const AppSettingsModel();

  DashboardStats _stats = const DashboardStats(
    totalCameras: 0,
    activeCameras: 0,
    disconnectedCameras: 0,
    totalDetectedObjects: 0,
    peopleDetected: 0,
    vehiclesDetected: 0,
    activeZones: 0,
    totalAlerts: 0,
    todaysEvents: 0,
  );

  bool _loading = false;
  String? _error;

  List<CameraModel> get cameras => _cameras;
  List<ZoneModel> get zones => _zones;
  List<DetectionEventModel> get events => _events;
  AppSettingsModel get appSettings => _appSettings;
  DashboardStats get stats => _stats;
  bool get loading => _loading;
  String? get error => _error;

  Future<void> loadData() async {
    _loading = true;
    _error = null;
    notifyListeners();
    try {
      final cameras = await ApiService.fetchCameras();
      final zones = await ApiService.fetchZones();
      final events = await ApiService.fetchEvents();
      final stats = await ApiService.fetchDashboardStats();
      final appSettings = await ApiService.fetchSettings();
      _cameras
        ..clear()
        ..addAll(cameras);
      _zones
        ..clear()
        ..addAll(zones);
      _events
        ..clear()
        ..addAll(events);
      _stats = stats;
      _appSettings = appSettings;
    } catch (error) {
      _error = error.toString();
    } finally {
      _loading = false;
      notifyListeners();
    }
  }

  Future<void> updateAppSettings(Map<String, dynamic> changes) async {
    _appSettings = await ApiService.updateSettings(changes);
    notifyListeners();
  }

  Future<void> toggleCamera(int cameraId, {required bool connect}) async {
    if (connect) {
      await ApiService.connectCamera(cameraId);
    } else {
      await ApiService.disconnectCamera(cameraId);
    }
    await loadData();
  }

  Future<void> addCamera({
    required String name,
    required String sourceUrl,
    required String cameraType,
  }) async {
    await ApiService.createCamera({
      'name': name,
      'source_url': sourceUrl,
      'camera_type': cameraType,
    });
    await loadData();
    if (_error != null) {
      throw Exception(
        'Camera was saved, but the camera list could not be refreshed: $_error',
      );
    }
  }

  Future<void> updateCamera({
    required int cameraId,
    required String name,
    required String sourceUrl,
    required String cameraType,
  }) async {
    await ApiService.updateCamera(cameraId, {
      'name': name,
      'source_url': sourceUrl,
      'camera_type': cameraType,
    });
    await loadData();
    if (_error != null) {
      throw Exception(
        'Camera was updated, but the camera list could not be refreshed: $_error',
      );
    }
  }

  Future<void> addZone({
    required int cameraId,
    required String name,
    required String type,
    required List<double> coordinates,
    required String color,
    required List<String> selectedCategories,
    required bool telegramEnabled,
  }) async {
    await ApiService.createZone({
      'camera_id': cameraId,
      'name': name,
      'zone_type': type,
      'coordinates': coordinates,
      'color': color,
      'enabled': true,
      'selected_categories': selectedCategories,
      'alert_enabled': true,
      'telegram_enabled': telegramEnabled,
    });
    await loadData();
  }

  Future<void> updateZone(ZoneModel zone, {bool? enabled}) async {
    final payload = zone.toJson()
      ..remove('id')
      ..remove('camera_id');
    if (enabled != null) payload['enabled'] = enabled;
    await ApiService.updateZone(zone.id, payload);
    await loadData();
  }

  Future<void> removeZone(int zoneId) async {
    await ApiService.deleteZone(zoneId);
    await loadData();
  }

  Future<void> removeCamera(int cameraId) async {
    await ApiService.deleteCamera(cameraId);
    await loadData();
  }
}
