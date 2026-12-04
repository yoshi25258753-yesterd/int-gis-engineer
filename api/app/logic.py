"""純粋な計算ロジック（DBに依存しない部分）。テストしやすいよう分離している。"""
import math

EARTH_RADIUS_M = 6_371_000
CHECKIN_RADIUS_M = 200
MAX_GPS_ACCURACY_M = 50
COOLDOWN_SECONDS = 60 * 60  # 同じスポットへの連続チェックイン間隔
XP_PER_CHECKIN = 10
XP_PER_LEVEL = 100


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """2点間の距離（メートル）を haversine 式で返す。"""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def level_for_xp(xp: int) -> int:
    return xp // XP_PER_LEVEL + 1


def next_level_xp(xp: int) -> int:
    return level_for_xp(xp) * XP_PER_LEVEL
