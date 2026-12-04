"""湘南リアルRPG API（個人用・単一ユーザー前提）。"""
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import db
from .logic import (
    CHECKIN_RADIUS_M,
    COOLDOWN_SECONDS,
    MAX_GPS_ACCURACY_M,
    XP_PER_CHECKIN,
    haversine_m,
    level_for_xp,
    next_level_xp,
)

app = FastAPI(title="Shonan Real RPG API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    db.init_db()


def _progress_dict(conn) -> dict:
    row = conn.execute("SELECT xp FROM progress WHERE id = 1").fetchone()
    xp = row["xp"]
    checkins = conn.execute("SELECT COUNT(*) FROM checkins").fetchone()[0]
    done = conn.execute("SELECT COUNT(*) FROM quests WHERE completed_at IS NOT NULL").fetchone()[0]
    total = conn.execute("SELECT COUNT(*) FROM quests").fetchone()[0]
    return {
        "xp": xp,
        "level": level_for_xp(xp),
        "next_level_xp": next_level_xp(xp),
        "checkin_count": checkins,
        "completed_quests": done,
        "total_quests": total,
    }


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/spots")
def list_spots(category: str | None = Query(default=None)) -> list[dict]:
    with db.connect() as conn:
        if category:
            rows = conn.execute("SELECT * FROM spots WHERE category = ? ORDER BY id", (category,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM spots ORDER BY id").fetchall()
        quests = {q["spot_id"]: q for q in conn.execute("SELECT * FROM quests").fetchall()}
        visited = {r[0] for r in conn.execute("SELECT DISTINCT spot_id FROM checkins").fetchall()}
    result = []
    for row in rows:
        spot = dict(row)
        q = quests.get(spot["id"])
        spot["quest"] = (
            {"id": q["id"], "title": q["title"], "description": q["description"],
             "reward_xp": q["reward_xp"], "completed": q["completed_at"] is not None}
            if q else None
        )
        spot["visited"] = spot["id"] in visited
        result.append(spot)
    return result


@app.get("/spots/{spot_id}")
def get_spot(spot_id: int) -> dict:
    spots = list_spots(category=None)
    for spot in spots:
        if spot["id"] == spot_id:
            return spot
    raise HTTPException(status_code=404, detail="spot not found")


@app.get("/quests")
def list_quests() -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT q.*, s.name AS spot_name FROM quests q JOIN spots s ON s.id = q.spot_id ORDER BY q.id"
        ).fetchall()
    return [
        {**dict(r), "completed": r["completed_at"] is not None} for r in rows
    ]


@app.get("/progress")
def get_progress() -> dict:
    with db.connect() as conn:
        return _progress_dict(conn)


class CheckinRequest(BaseModel):
    spot_id: int
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, gt=0)


@app.post("/checkins")
def create_checkin(req: CheckinRequest) -> dict:
    # GPS 精度バリデーション：精度が悪すぎる位置情報は受け付けない
    if req.accuracy_m is not None and req.accuracy_m > MAX_GPS_ACCURACY_M:
        raise HTTPException(
            status_code=400,
            detail=f"GPS accuracy too low: {req.accuracy_m:.0f}m > {MAX_GPS_ACCURACY_M}m",
        )
    now = datetime.now(timezone.utc)
    with db.connect() as conn:
        spot = conn.execute("SELECT * FROM spots WHERE id = ?", (req.spot_id,)).fetchone()
        if spot is None:
            raise HTTPException(status_code=404, detail="spot not found")

        # サーバー側で距離判定する（クライアントの自己申告は信用しない）
        distance = haversine_m(req.lat, req.lng, spot["lat"], spot["lng"])
        if distance > CHECKIN_RADIUS_M:
            raise HTTPException(
                status_code=400,
                detail=f"too far from spot: {distance:.0f}m > {CHECKIN_RADIUS_M}m",
            )

        last = conn.execute(
            "SELECT checked_at FROM checkins WHERE spot_id = ? ORDER BY checked_at DESC LIMIT 1",
            (req.spot_id,),
        ).fetchone()
        if last is not None:
            elapsed = (now - datetime.fromisoformat(last["checked_at"])).total_seconds()
            if elapsed < COOLDOWN_SECONDS:
                raise HTTPException(status_code=409, detail="cooldown: please wait before checking in again")

        conn.execute(
            "INSERT INTO checkins (spot_id, checked_at, lat, lng, gps_accuracy_m) VALUES (?, ?, ?, ?, ?)",
            (req.spot_id, now.isoformat(), req.lat, req.lng, req.accuracy_m),
        )

        gained = XP_PER_CHECKIN
        completed_quests = []
        for quest in conn.execute(
            "SELECT * FROM quests WHERE spot_id = ? AND completed_at IS NULL", (req.spot_id,)
        ).fetchall():
            conn.execute(
                "UPDATE quests SET completed_at = ? WHERE id = ?", (now.isoformat(), quest["id"])
            )
            gained += quest["reward_xp"]
            completed_quests.append(
                {"id": quest["id"], "title": quest["title"], "reward_xp": quest["reward_xp"]}
            )

        conn.execute(
            "UPDATE progress SET xp = xp + ?, updated_at = ? WHERE id = 1",
            (gained, now.isoformat()),
        )
        progress = _progress_dict(conn)

    return {
        "spot_id": req.spot_id,
        "distance_m": round(distance, 1),
        "xp_gained": gained,
        "completed_quests": completed_quests,
        "progress": progress,
    }
