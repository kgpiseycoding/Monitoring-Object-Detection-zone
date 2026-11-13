class DashboardStats {
  final int totalCameras;
  final int activeCameras;
  final int disconnectedCameras;
  final int totalDetectedObjects;
  final int peopleDetected;
  final int vehiclesDetected;
  final int activeZones;
  final int totalAlerts;
  final int todaysEvents;

  const DashboardStats({
    required this.totalCameras,
    required this.activeCameras,
    required this.disconnectedCameras,
    required this.totalDetectedObjects,
    required this.peopleDetected,
    required this.vehiclesDetected,
    required this.activeZones,
    required this.totalAlerts,
    required this.todaysEvents,
  });

  factory DashboardStats.fromJson(Map<String, dynamic> json) {
    return DashboardStats(
      totalCameras: json['total_cameras'] ?? 0,
      activeCameras: json['active_cameras'] ?? 0,
      disconnectedCameras: json['disconnected_cameras'] ?? 0,
      totalDetectedObjects: json['total_detected_objects'] ?? 0,
      peopleDetected: json['people_detected'] ?? 0,
      vehiclesDetected: json['vehicles_detected'] ?? 0,
      activeZones: json['active_zones'] ?? 0,
      totalAlerts: json['total_alerts'] ?? 0,
      todaysEvents: json['todays_events'] ?? 0,
    );
  }
}
