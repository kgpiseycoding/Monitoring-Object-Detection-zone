import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../models/app_settings.dart';
import '../models/camera.dart';
import '../models/detection_event.dart';
import '../models/statistics.dart';
import '../models/zone.dart';

class ApiService {
  static String _baseUrl = const String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://127.0.0.1:8000',
  );
  static String get baseUrl => _baseUrl;
  static const Duration _timeout = Duration(seconds: 8);

  static Future<void> initialize() async {
    final preferences = await SharedPreferences.getInstance();
    final savedBaseUrl = preferences.getString('api_base_url');
    if (savedBaseUrl != null) _baseUrl = savedBaseUrl;
  }

  static Future<void> updateBaseUrl(String value) async {
    final candidate = value.trim().replaceFirst(RegExp(r'/+$'), '');
    final uri = Uri.tryParse(candidate);
    if (uri == null ||
        !{'http', 'https'}.contains(uri.scheme) ||
        uri.host.isEmpty ||
        uri.userInfo.isNotEmpty ||
        uri.query.isNotEmpty ||
        uri.fragment.isNotEmpty) {
      throw const FormatException('Enter a valid HTTP or HTTPS backend URL.');
    }

    final response = await http
        .get(Uri.parse('$candidate/health'))
        .timeout(_timeout);
    if (response.statusCode != 200) {
      throw _requestError('Backend health check failed', response);
    }

    final preferences = await SharedPreferences.getInstance();
    final saved = await preferences.setString('api_base_url', candidate);
    if (!saved) throw Exception('Could not save the backend URL.');
    _baseUrl = candidate;
  }

  static Exception _requestError(String action, http.Response response) {
    try {
      final body = jsonDecode(response.body);
      if (body is Map<String, dynamic> && body['detail'] is String) {
        return Exception('$action: ${body['detail']}');
      }
    } on FormatException {
      // Use the status code below for non-JSON responses.
    }
    return Exception('$action (HTTP ${response.statusCode})');
  }

  static Future<List<CameraModel>> fetchCameras() async {
    final response = await http
        .get(Uri.parse('$baseUrl/api/cameras'))
        .timeout(_timeout);
    if (response.statusCode != 200) {
      throw _requestError('Unable to load cameras', response);
    }
    final decoded = jsonDecode(response.body) as List<dynamic>;
    return decoded
        .map((item) => CameraModel.fromJson(Map<String, dynamic>.from(item)))
        .toList();
  }

  static Future<AppSettingsModel> fetchSettings() async {
    final response = await http
        .get(Uri.parse('$baseUrl/api/settings'))
        .timeout(_timeout);
    if (response.statusCode != 200) {
      throw _requestError('Unable to load settings', response);
    }
    return AppSettingsModel.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  static Future<AppSettingsModel> updateSettings(
    Map<String, dynamic> changes,
  ) async {
    final response = await http
        .put(
          Uri.parse('$baseUrl/api/settings'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode(changes),
        )
        .timeout(_timeout);
    if (response.statusCode != 200) {
      throw _requestError('Unable to save settings', response);
    }
    return AppSettingsModel.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  static Future<List<ZoneModel>> fetchZones() async {
    final response = await http.get(Uri.parse('$baseUrl/api/zones'));
    if (response.statusCode != 200) throw Exception('Unable to load zones');
    final decoded = jsonDecode(response.body) as List<dynamic>;
    return decoded
        .map((item) => ZoneModel.fromJson(Map<String, dynamic>.from(item)))
        .toList();
  }

  static Future<List<DetectionEventModel>> fetchEvents() async {
    final response = await http.get(Uri.parse('$baseUrl/api/events'));
    if (response.statusCode != 200) throw Exception('Unable to load events');
    final decoded = jsonDecode(response.body) as List<dynamic>;
    return decoded
        .map(
          (item) =>
              DetectionEventModel.fromJson(Map<String, dynamic>.from(item)),
        )
        .toList();
  }

  static String eventSnapshotUrl(int eventId) =>
      '$baseUrl/api/events/$eventId/snapshot';

  static Future<DashboardStats> fetchDashboardStats() async {
    final response = await http.get(Uri.parse('$baseUrl/api/statistics'));
    if (response.statusCode != 200) throw Exception('Unable to load stats');
    final decoded = jsonDecode(response.body) as Map<String, dynamic>;
    return DashboardStats.fromJson(decoded);
  }

  static Future<void> connectCamera(int cameraId) async {
    final response = await http.post(
      Uri.parse('$baseUrl/api/cameras/$cameraId/connect'),
    );
    if (response.statusCode != 200) throw Exception('Unable to connect camera');
  }

  static Future<void> disconnectCamera(int cameraId) async {
    final response = await http.post(
      Uri.parse('$baseUrl/api/cameras/$cameraId/disconnect'),
    );
    if (response.statusCode != 200) {
      throw Exception('Unable to disconnect camera');
    }
  }

  static Future<void> createCamera(Map<String, dynamic> payload) async {
    final response = await http
        .post(
          Uri.parse('$baseUrl/api/cameras'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode(payload),
        )
        .timeout(_timeout);
    if (response.statusCode != 200 && response.statusCode != 201) {
      throw _requestError('Unable to save camera', response);
    }
  }

  static Future<void> updateCamera(
    int cameraId,
    Map<String, dynamic> payload,
  ) async {
    final response = await http
        .put(
          Uri.parse('$baseUrl/api/cameras/$cameraId'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode(payload),
        )
        .timeout(_timeout);
    if (response.statusCode != 200) {
      throw _requestError('Unable to update camera', response);
    }
  }

  static Future<void> createZone(Map<String, dynamic> payload) async {
    final response = await http.post(
      Uri.parse('$baseUrl/api/zones'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    if (response.statusCode != 200 && response.statusCode != 201) {
      throw _requestError('Unable to create zone', response);
    }
  }

  static Future<void> updateZone(
    int zoneId,
    Map<String, dynamic> payload,
  ) async {
    final response = await http.put(
      Uri.parse('$baseUrl/api/zones/$zoneId'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    if (response.statusCode != 200) {
      throw _requestError('Unable to update zone', response);
    }
  }

  static Future<void> deleteZone(int zoneId) async {
    final response = await http.delete(Uri.parse('$baseUrl/api/zones/$zoneId'));
    if (response.statusCode != 200) {
      throw _requestError('Unable to delete zone', response);
    }
  }

  static Future<void> deleteCamera(int cameraId) async {
    final response = await http.delete(
      Uri.parse('$baseUrl/api/cameras/$cameraId'),
    );
    if (response.statusCode != 200) throw Exception('Unable to delete camera');
  }
}
