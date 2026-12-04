import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import "./style.css";

interface Quest {
  id: number;
  title: string;
  description: string;
  reward_xp: number;
  completed: boolean;
}

interface Spot {
  id: number;
  name: string;
  lat: number;
  lng: number;
  category: string;
  description: string;
  quest: Quest | null;
  visited: boolean;
}

interface Progress {
  xp: number;
  level: number;
  next_level_xp: number;
  checkin_count: number;
  completed_quests: number;
  total_quests: number;
}

interface MyLocation {
  lat: number;
  lng: number;
  accuracy_m: number;
  virtual: boolean;
}

const API_BASE = "/api";
const CHECKIN_RADIUS_M = 200;
const SHONAN_CENTER: [number, number] = [139.49, 35.315]; // 藤沢〜江の島あたり

let spots: Spot[] = [];
let selected: Spot | null = null;
let myLocation: MyLocation | null = null;
let markers = new Map<number, maplibregl.Marker>();
let myMarker: maplibregl.Marker | null = null;

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;

const map = new maplibregl.Map({
  container: "map",
  style: {
    version: 8,
    sources: {
      gsi: {
        type: "raster",
        tiles: ["https://cyberjapandata.gsi.go.jp/xyz/std/{z}/{x}/{y}.png"],
        tileSize: 256,
        attribution: "地理院タイル（国土地理院）",
      },
    },
    layers: [{ id: "gsi", type: "raster", source: "gsi" }],
  },
  center: SHONAN_CENTER,
  zoom: 11,
});
map.addControl(new maplibregl.NavigationControl(), "top-right");
map.addControl(new maplibregl.AttributionControl({ compact: false }), "bottom-right");

function haversineM(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const R = 6_371_000;
  const toRad = (d: number) => (d * Math.PI) / 180;
  const a =
    Math.sin(toRad(lat2 - lat1) / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(toRad(lng2 - lng1) / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

function renderProgress(p: Progress) {
  $("level").textContent = `Lv. ${p.level}`;
  $("xp-text").textContent =
    `XP ${p.xp} / 次のレベルまで ${p.next_level_xp}（チェックイン ${p.checkin_count} / クエスト ${p.completed_quests}/${p.total_quests}）`;
  const prevThreshold = (p.level - 1) * 100;
  $("xp-bar").style.width = `${Math.min(100, ((p.xp - prevThreshold) / 100) * 100)}%`;
}

function renderSpotList() {
  const filter = $<HTMLSelectElement>("category-filter").value;
  const list = $("spot-list");
  list.innerHTML = "";
  for (const spot of spots) {
    if (filter && spot.category !== filter) continue;
    const li = document.createElement("li");
    li.className = "spot-item" + (selected?.id === spot.id ? " selected" : "");
    const dist = myLocation
      ? `${Math.round(haversineM(myLocation.lat, myLocation.lng, spot.lat, spot.lng))}m`
      : "-";
    li.innerHTML = `<strong></strong><span class="meta"></span>`;
    li.querySelector("strong")!.textContent = `${spot.visited ? "✓ " : ""}${spot.name}`;
    li.querySelector(".meta")!.textContent = `${spot.category} / ${dist}`;
    li.addEventListener("click", () => selectSpot(spot, true));
    list.appendChild(li);
  }
}

function renderMarkers() {
  for (const m of markers.values()) m.remove();
  markers.clear();
  for (const spot of spots) {
    const el = document.createElement("div");
    el.className = "marker" + (spot.visited ? " visited" : "");
    el.textContent = spot.visited ? "✓" : "📍";
    const marker = new maplibregl.Marker({ element: el })
      .setLngLat([spot.lng, spot.lat])
      .addTo(map);
    el.addEventListener("click", (e) => {
      e.stopPropagation();
      selectSpot(spot, false);
    });
    markers.set(spot.id, marker);
  }
}

function selectSpot(spot: Spot, fly: boolean) {
  selected = spot;
  if (fly) map.flyTo({ center: [spot.lng, spot.lat], zoom: Math.max(map.getZoom(), 14) });
  $("detail-empty").hidden = true;
  $("detail").hidden = false;
  $("detail-name").textContent = spot.name;
  $("detail-category").textContent = spot.category;
  updateDetailDistance();
  $("detail-description").textContent = spot.description;
  const questBox = $("detail-quest");
  if (spot.quest) {
    questBox.textContent = `クエスト「${spot.quest.title}」: ${spot.quest.description}` +
      `（報酬 ${spot.quest.reward_xp} XP）${spot.quest.completed ? " ― 達成済み" : ""}`;
  } else {
    questBox.textContent = "クエストはありません。";
  }
  $("checkin-result").textContent = "";
  renderSpotList();
}

function updateDetailDistance() {
  if (!selected) return;
  $("detail-distance").textContent = myLocation
    ? `現在地から約 ${Math.round(haversineM(myLocation.lat, myLocation.lng, selected.lat, selected.lng))}m`
    : "現在地未取得";
  const btn = $<HTMLButtonElement>("btn-checkin");
  btn.disabled = !myLocation;
}

function setMyLocation(loc: MyLocation) {
  myLocation = loc;
  if (myMarker) myMarker.remove();
  const el = document.createElement("div");
  el.className = "my-location" + (loc.virtual ? " virtual" : "");
  el.textContent = loc.virtual ? "仮" : "●";
  myMarker = new maplibregl.Marker({ element: el }).setLngLat([loc.lng, loc.lat]).addTo(map);
  $("location-status").textContent = loc.virtual
    ? `デモモード: 仮想の現在地 (${loc.lat.toFixed(5)}, ${loc.lng.toFixed(5)})`
    : `現在地を取得しました (${loc.lat.toFixed(5)}, ${loc.lng.toFixed(5)} / 精度 約${Math.round(loc.accuracy_m)}m)`;
  renderSpotList();
  updateDetailDistance();
}

async function refresh() {
  spots = await fetchJson<Spot[]>("/spots");
  renderMarkers();
  renderSpotList();
  if (selected) {
    const updated = spots.find((s) => s.id === selected!.id);
    if (updated) selectSpot(updated, false);
  }
  renderProgress(await fetchJson<Progress>("/progress"));
}

async function init() {
  spots = await fetchJson<Spot[]>("/spots");
  const filter = $<HTMLSelectElement>("category-filter");
  for (const category of [...new Set(spots.map((s) => s.category))]) {
    const opt = document.createElement("option");
    opt.value = category;
    opt.textContent = category;
    filter.appendChild(opt);
  }
  filter.addEventListener("change", renderSpotList);
  renderMarkers();
  renderSpotList();
  renderProgress(await fetchJson<Progress>("/progress"));
}

$("btn-geolocate").addEventListener("click", () => {
  if (!navigator.geolocation) {
    $("location-status").textContent = "この環境では位置情報が使えません。デモモードを使ってください。";
    return;
  }
  navigator.geolocation.getCurrentPosition(
    (pos) =>
      setMyLocation({
        lat: pos.coords.latitude,
        lng: pos.coords.longitude,
        accuracy_m: pos.coords.accuracy,
        virtual: false,
      }),
    () => {
      $("location-status").textContent = "現在地を取得できませんでした。デモモードを使ってください。";
    },
    { enableHighAccuracy: true, timeout: 10000 },
  );
});

map.on("click", (e) => {
  if (!$<HTMLInputElement>("demo-mode").checked) return;
  // デモモードでは GPS 精度を 10m とみなしてサーバー側バリデーションを通す
  setMyLocation({ lat: e.lngLat.lat, lng: e.lngLat.lng, accuracy_m: 10, virtual: true });
});

$("btn-checkin").addEventListener("click", async () => {
  if (!selected || !myLocation) return;
  const result = $("checkin-result");
  try {
    const body = await fetchJson<{
      distance_m: number;
      xp_gained: number;
      completed_quests: { title: string }[];
    }>("/checkins", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        spot_id: selected.id,
        lat: myLocation.lat,
        lng: myLocation.lng,
        accuracy_m: myLocation.accuracy_m,
      }),
    });
    const questText = body.completed_quests.length
      ? ` クエスト「${body.completed_quests.map((q) => q.title).join("」「")}」達成！`
      : "";
    result.textContent = `チェックイン成功（距離 ${body.distance_m}m、+${body.xp_gained} XP）。${questText}`;
    await refresh();
  } catch (err) {
    result.textContent = `チェックインできませんでした: ${err instanceof Error ? err.message : err}` +
      `（成立条件: スポットから ${CHECKIN_RADIUS_M}m 以内）`;
  }
});

init().catch((err) => {
  $("location-status").textContent =
    `API に接続できませんでした。API が起動しているか確認してください (${err instanceof Error ? err.message : err})`;
});
