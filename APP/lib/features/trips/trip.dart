class Stop {
  final int id, sequence;
  final String name;
  final bool done;
  final bool coordinatorSigned; // chỉ có ở điểm giao
  final List<String> orderCodes;

  Stop.fromJson(Map<String, dynamic> j)
      : id = j['id'],
        sequence = j['sequence'],
        name = j['name'] ?? '',
        done = j['done_at'] != null,
        coordinatorSigned = j['coordinator_signed'] ?? false,
        orderCodes = List<String>.from(j['order_codes'] ?? []);
}

class Trip {
  final int id;
  final String code, status, statusDisplay;
  final double? weight;
  final int currentPickup, currentDelivery, pickupTotal, deliveryTotal;
  final String? sealNumber;
  final List<Stop> pickups, deliveries;
  final List<String> histories;

  Trip.fromJson(Map<String, dynamic> j)
      : id = j['id'],
        code = j['trip_code'],
        status = j['status'],
        statusDisplay = j['status_display'] ?? j['status'],
        weight = (j['weight_carrying'] as num?)?.toDouble(),
        currentPickup = j['current_pickup'],
        currentDelivery = j['current_delivery'],
        pickupTotal = j['pickup_total'] ?? 0,
        deliveryTotal = j['delivery_total'] ?? 0,
        sealNumber = j['seal_number'],
        pickups = [for (final p in j['pickups'] ?? []) Stop.fromJson(p)],
        deliveries = [for (final d in j['deliveries'] ?? []) Stop.fromJson(d)],
        histories = [for (final h in j['histories'] ?? []) h['status_trip'] ?? ''];
}