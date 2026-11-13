def detection_is_in_zone(detection: dict, zone: dict) -> bool:
    center = detection.get('center_normalized')
    coordinates = zone.get('coordinates', [])
    if not center or len(center) != 2:
        return False

    x, y = center
    if not (0 <= x <= 1 and 0 <= y <= 1):
        return False

    if zone.get('zone_type') == 'rectangle':
        if len(coordinates) != 4:
            return False
        left, top, right, bottom = coordinates
        left, right = sorted((left, right))
        top, bottom = sorted((top, bottom))
        return left <= x <= right and top <= y <= bottom

    if zone.get('zone_type') != 'polygon' or len(coordinates) < 6 or len(coordinates) % 2:
        return False

    points = list(zip(coordinates[::2], coordinates[1::2]))
    inside = False
    previous_x, previous_y = points[-1]
    for current_x, current_y in points:
        if (current_y > y) != (previous_y > y):
            crossing_x = (previous_x - current_x) * (y - current_y) / (
                previous_y - current_y
            ) + current_x
            if x < crossing_x:
                inside = not inside
        previous_x, previous_y = current_x, current_y
    return inside
