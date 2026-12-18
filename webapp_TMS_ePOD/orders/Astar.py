import osmnx as ox
import math
import heapq
from itertools import permutations

GRAPH_PATH = "Hanoi_drive.graphml"
G = ox.load_graphml(GRAPH_PATH)

def haversine_distance(lat1, lon1, lat2, lon2):
    """
    Tính khoảng cách đường chim bay giữa 2 tọa độ.
    Đơn vị: mét.
    """
    R = 6371000  # bán kính Trái Đất (m)
    lat1 = math.radians(lat1)
    lon1 = math.radians(lon1)
    lat2 = math.radians(lat2)
    lon2 = math.radians(lon2)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a),math.sqrt(1 - a))
    return R * c

def heuristic(G, node, goal):
    """
    Hàm heuristic h(n).

    Ước lượng khoảng cách từ node hiện tại
    đến node đích bằng Haversine.
    """
    lat1 = G.nodes[node]["y"]
    lon1 = G.nodes[node]["x"]
    lat2 = G.nodes[goal]["y"]
    lon2 = G.nodes[goal]["x"]
    return haversine_distance(
        lat1,
        lon1,
        lat2,
        lon2
    )


def astar(G, start, goal):
    """
    Thuật toán A*.

    G     : Graph đường bộ OSM
    start : node bắt đầu
    goal  : node đích

    Trả về:
        route    : danh sách node
        distance : tổng chiều dài tuyến (m)
    """
    # Priority Queue
    open_set = []
    # f(n) = g(n) + h(n)
    heapq.heappush(open_set,(0, 0, start))
    # Lưu node trước đó
    came_from = {}
    # g(n): chi phí thực tế từ start đến node
    g_score = {start: 0}
    while open_set:
        current_f, current_g, current = heapq.heappop(open_set)
        # Bỏ những phần tử cũ trong priority queue
        if current_g != g_score.get(current):
            continue
        # Đã đến đích
        if current == goal:
            route = []
            while current in came_from:
                route.append(current)
                current = came_from[current]
            route.append(start)
            route.reverse()
            return route, g_score[goal]
        # Duyệt các node kế tiếp
        for neighbor in G.successors(current):
            edge_data = G.get_edge_data(current,neighbor)
            # Vì OSMnx sử dụng MultiDiGraph,
            # có thể có nhiều edge giữa 2 node.
            distance = min(data["length"]for data in edge_data.values())
            # Chi phí nếu đi qua neighbor
            tentative_g = ( g_score[current]+ distance)
            # Nếu tìm được đường tốt hơn
            if neighbor not in g_score or tentative_g < g_score[neighbor]:
                came_from[neighbor] = current

                g_score[neighbor] = tentative_g
                # h(n)
                h = heuristic(G,neighbor,goal)
                # f(n) = g(n) + h(n)
                f = tentative_g + h
                heapq.heappush(open_set,(f,tentative_g,neighbor))
    # Không tìm thấy đường
    return None, float("inf")

def find_route(
    pickup_latitude,
    pickup_longitude,
    delivery_latitude,
    delivery_longitude
):

    pickup_node = ox.distance.nearest_nodes(
        G,
        X=pickup_longitude,
        Y=pickup_latitude
    )

    delivery_node = ox.distance.nearest_nodes(
        G,
        X=delivery_longitude,
        Y=delivery_latitude
    )

    route, distance = astar(
        G,
        pickup_node,
        delivery_node
    )
    if route is None:
        return None, None
    route_coordinates = route_to_coordinates(route)
    return route_coordinates, distance

def route_to_coordinates(route):
    coordinates = []
    for node in route:
        lat = G.nodes[node]["y"]
        lon = G.nodes[node]["x"]
        coordinates.append([lat, lon])
    return coordinates

def find_route_multi(data):
    """
    Nối đường đi A* qua các điểm theo ĐÚNG thứ tự đã cho.

    points: list các tuple (lat, lon), thứ tự ghé là thứ tự trong list.

    Trả về:
        route_coordinates : list [lat, lon] của toàn bộ tuyến
        total_distance    : tổng chiều dài (m)
    Nếu có đoạn không tìm được đường thì trả về (None, None).
    """
    stops = data

    names = [s["name"] for s in stops]
    points = [(s["lat"], s["lng"]) for s in stops]
    n = len(points)
    if n < 2:
        return None, None

    # Đưa từng tọa độ về node gần nhất trên đồ thị
    nodes = [ox.distance.nearest_nodes(G, X=lon, Y=lat) for lat, lon in points]

    full_route = []
    total_distance = 0
    cache = {}
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            route, dist = astar(G, nodes[i], nodes[j])
            cache[(i, j)] = (route, dist)

    # 3. Duyệt tất cả hoán vị của các điểm trung gian
    start_idx = 0
    end_idx = n - 1
    middle = list(range(1, n - 1))

    best_order = None
    best_distance = float("inf")

    for perm in permutations(middle):
        order = [start_idx, *perm, end_idx]

        total = 0
        for a, b in zip(order, order[1:]):
            total += cache[(a, b)][1]
            if total >= best_distance:   # cắt nhánh sớm
                break

        if total < best_distance:
            best_distance = total
            best_order = order

    if best_order is None:
        return None, None, None   # không có tuyến nào đi được

    # 4. Nối các đoạn của thứ tự tốt nhất thành 1 tuyến liền mạch
    for a, b in zip(best_order, best_order[1:]):
        segment = cache[(a, b)][0]
        if full_route:
            segment = segment[1:]   # bỏ node đầu vì trùng node cuối đoạn trước
        full_route.extend(segment)

    # Chạy A* cho từng đoạn liên tiếp: 0->1, 1->2, ..., n-2 -> n-1
    # for a, b in zip(nodes, nodes[1:]):
    #     if a == b:                      # hai điểm rơi vào cùng 1 node, bỏ qua
    #         continue
    #     segment, dist = astar(G, a, b)
    #     if segment is None:             # đoạn này không có đường đi
    #         return None, None

    #     if full_route:
    #         segment = segment[1:]       # bỏ node đầu vì trùng node cuối đoạn trước
    #     full_route.extend(segment)
    #     total_distance += dist

    if not full_route:
        return None, None

    ordered_names = [stops[i] for i in best_order]

    return route_to_coordinates(full_route), total_distance, ordered_names