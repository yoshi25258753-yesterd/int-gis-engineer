import pytest
from fastapi.testclient import TestClient

from app.logic import haversine_m, level_for_xp


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SHONAN_DB_PATH", str(tmp_path / "test.db"))
    from app.main import app

    with TestClient(app) as c:
        yield c


def test_haversine_same_point_is_zero():
    assert haversine_m(35.3, 139.48, 35.3, 139.48) == 0


def test_haversine_known_distance():
    # 江の島 → 鎌倉大仏 はおよそ 5.4km
    d = haversine_m(35.3000, 139.4789, 35.3169, 139.5357)
    assert 5000 < d < 5800


def test_level_for_xp():
    assert level_for_xp(0) == 1
    assert level_for_xp(99) == 1
    assert level_for_xp(100) == 2
    assert level_for_xp(250) == 3


def _first_spot(client):
    spots = client.get("/spots").json()
    assert len(spots) >= 10
    return spots[0]


def test_spots_and_filter(client):
    spot = _first_spot(client)
    filtered = client.get("/spots", params={"category": spot["category"]}).json()
    assert filtered and all(s["category"] == spot["category"] for s in filtered)
    assert client.get(f"/spots/{spot['id']}").status_code == 200
    assert client.get("/spots/99999").status_code == 404


def test_checkin_success_completes_quest_and_grants_xp(client):
    spot = _first_spot(client)
    before = client.get("/progress").json()
    res = client.post(
        "/checkins",
        json={"spot_id": spot["id"], "lat": spot["lat"], "lng": spot["lng"], "accuracy_m": 10},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["distance_m"] == 0
    assert body["xp_gained"] == 10 + spot["quest"]["reward_xp"]
    assert body["completed_quests"] and body["completed_quests"][0]["id"] == spot["quest"]["id"]

    after = client.get("/progress").json()
    assert after["xp"] == before["xp"] + body["xp_gained"]
    assert after["checkin_count"] == before["checkin_count"] + 1
    assert after["completed_quests"] == before["completed_quests"] + 1

    quests = client.get("/quests").json()
    quest = next(q for q in quests if q["id"] == spot["quest"]["id"])
    assert quest["completed"] is True


def test_checkin_too_far_rejected(client):
    spot = _first_spot(client)
    # スポットから約1km北では成立しない
    res = client.post(
        "/checkins",
        json={"spot_id": spot["id"], "lat": spot["lat"] + 0.009, "lng": spot["lng"], "accuracy_m": 10},
    )
    assert res.status_code == 400
    assert client.get("/progress").json()["checkin_count"] == 0


def test_checkin_poor_gps_accuracy_rejected(client):
    spot = _first_spot(client)
    res = client.post(
        "/checkins",
        json={"spot_id": spot["id"], "lat": spot["lat"], "lng": spot["lng"], "accuracy_m": 200},
    )
    assert res.status_code == 400


def test_checkin_cooldown(client):
    spot = _first_spot(client)
    payload = {"spot_id": spot["id"], "lat": spot["lat"], "lng": spot["lng"], "accuracy_m": 10}
    assert client.post("/checkins", json=payload).status_code == 200
    assert client.post("/checkins", json=payload).status_code == 409


def test_checkin_unknown_spot(client):
    res = client.post(
        "/checkins", json={"spot_id": 99999, "lat": 35.3, "lng": 139.48, "accuracy_m": 10}
    )
    assert res.status_code == 404
