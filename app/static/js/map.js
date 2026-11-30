/* map.js — Leaflet Live GPS Telemetry Map & Station-Level Coordinate Fallback */

const MAJOR_STATION_COORDS = {
  NDLS: [28.6419, 77.2194], DLI: [28.6619, 77.2274], NZM: [28.5880, 77.2512], ANVT: [28.6502, 77.3150],
  GKP: [26.7595, 83.3818], GKC: [26.7540, 83.4105], BNRS: [25.3065, 82.9718], BSB: [25.3264, 82.9866],
  DDU: [25.2768, 83.1200], MGS: [25.2768, 83.1200], LKO: [26.8317, 80.9225], CNB: [26.4539, 80.3510],
  PRYJ: [25.4448, 81.8256], ALD: [25.4448, 81.8256], AGC: [27.1578, 77.9899], MTJ: [27.4793, 77.6746],
  GWL: [26.2144, 78.1820], JHS: [25.4446, 78.5553], VGLJ: [25.4446, 78.5553], BPL: [23.2683, 77.4136],
  RKMP: [23.2216, 77.4388], INDB: [22.7177, 75.8682], UJN: [23.1782, 75.7809], ET: [22.6152, 77.7676],
  JBP: [23.1659, 79.9498], NGP: [21.1526, 79.0882], PUNE: [18.5289, 73.8744], CSMT: [18.9398, 72.8355],
  MMCT: [18.9696, 72.8193], BDTS: [19.0626, 72.8407], LTT: [19.0698, 72.8910], BVI: [19.2288, 72.8566],
  ST: [21.2051, 72.8409], BRC: [22.3106, 73.1809], ADI: [23.0265, 72.6008], KOTA: [25.2236, 75.8810],
  RTM: [23.3372, 75.0478], JP: [26.9196, 75.7878], JU: [26.2839, 73.0226], ASR: [31.6331, 74.8673],
  LDH: [30.9120, 75.8477], UMB: [30.3375, 76.8278], CDG: [30.7018, 76.8213], HW: [29.9478, 78.1558],
  DDN: [30.3144, 78.0333], PNBE: [25.6033, 85.1376], HWH: [22.5839, 88.3426], SDAH: [22.5673, 88.3708],
  MAS: [13.0827, 80.2755], SBC: [12.9781, 77.5715], SC: [17.4334, 78.5016], HYB: [17.3924, 78.4673],
  BZA: [16.5186, 80.6197], VSKP: [17.7222, 83.2896], BBS: [20.2669, 85.8434], PURI: [19.8080, 85.8390],
  GHY: [26.1818, 91.7510], MAU: [25.9417, 83.5611], DEOS: [26.5017, 83.7785], BTT: [26.3025, 83.9301],
  CC: [26.6476, 83.5880], SGRL: [24.1992, 82.6644],
};
const STATION_GEO_CACHE_KEY = 'railsaathi_station_geo_cache';

async function resolveStationCoords(stationObj) {
  if (!stationObj) return null;
  const code = String(stationObj.station_code || '').toUpperCase();
  if (code && MAJOR_STATION_COORDS[code]) {
    return { lat: MAJOR_STATION_COORDS[code][0], lon: MAJOR_STATION_COORDS[code][1] };
  }

  const name = String(stationObj.station_name || code || '').trim();
  if (!name) return null;

  try {
    const rawCache = localStorage.getItem(STATION_GEO_CACHE_KEY);
    const geoCache = rawCache ? JSON.parse(rawCache) : {};
    if (code && geoCache[code]) return geoCache[code];

    const query = `${name} railway station India`;
    const res = await fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(query)}`);
    if (!res.ok) return null;
    const arr = await res.json();
    if (Array.isArray(arr) && arr[0] && arr[0].lat && arr[0].lon) {
      const coords = { lat: parseFloat(arr[0].lat), lon: parseFloat(arr[0].lon) };
      if (code) {
        geoCache[code] = coords;
        localStorage.setItem(STATION_GEO_CACHE_KEY, JSON.stringify(geoCache));
      }
      return coords;
    }
  } catch (e) {}
  return null;
}

function getTileUrlForTheme(isDark) {
  return isDark
    ? 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png'
    : 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png';
}

function updateMapThemeTiles(prefix, isDark) {
  const map = leafletInstances[prefix];
  if (!map || typeof L === 'undefined') return;
  if (leafletTileLayers[prefix]) {
    map.removeLayer(leafletTileLayers[prefix]);
  }
  leafletTileLayers[prefix] = L.tileLayer(getTileUrlForTheme(isDark), {
    maxZoom: 18,
    attribution: '&copy; OpenStreetMap',
  }).addTo(map);
}

async function renderGpsMap(prefix, data) {
  const mapDiv = document.getElementById(`${prefix}-gps-map`);
  const emptyOverlay = document.getElementById(`${prefix}-gps-empty`);
  const coordsEl = document.getElementById(`${prefix}-gps-coords`);
  const speedPill = document.getElementById(`${prefix}-gps-speed-pill`);
  const card = document.getElementById(`${prefix}-gps-card`);
  if (card) card.classList.remove('hidden');

  const loc = data.current_location;
  const hasLiveGps = loc && typeof loc.latitude === 'number' && typeof loc.longitude === 'number';

  let lat = hasLiveGps ? loc.latitude : null;
  let lon = hasLiveGps ? loc.longitude : null;
  let fallbackStation = null;

  if (!hasLiveGps) {
    const refStation = data.last_reported_station || data.next_station || (data.all_stations && data.all_stations[0]) || null;
    if (refStation) {
      coordsEl.textContent = `Locating ${refStation.station_name} (${refStation.station_code})...`;
      const stCoords = await resolveStationCoords(refStation);
      if (stCoords) {
        lat = stCoords.lat;
        lon = stCoords.lon;
        fallbackStation = refStation;
      }
    }
  }

  if (lat == null || lon == null) {
    emptyOverlay.classList.remove('hidden');
    coordsEl.textContent = 'No live GPS ping (Schedule Estimate)';
    speedPill.classList.add('hidden');
    return;
  }

  emptyOverlay.classList.add('hidden');
  if (hasLiveGps) {
    coordsEl.textContent = `● Live GPS: ${lat.toFixed(4)}° N, ${lon.toFixed(4)}° E`;
  } else {
    coordsEl.textContent = `◎ Station Estimate: ${fallbackStation.station_name} (${fallbackStation.station_code}) • ${lat.toFixed(4)}° N, ${lon.toFixed(4)}° E`;
  }

  if (loc && loc.speed_kmh != null) {
    speedPill.textContent = `${Math.round(loc.speed_kmh)} km/h`;
    speedPill.classList.remove('hidden');
  } else if (!hasLiveGps) {
    speedPill.textContent = 'Station Est.';
    speedPill.classList.remove('hidden');
  } else {
    speedPill.classList.add('hidden');
  }

  if (typeof L === 'undefined' || !mapDiv) return;

  const isDark = document.documentElement.classList.contains('dark');
  if (!leafletInstances[prefix]) {
    leafletInstances[prefix] = L.map(mapDiv, { zoomControl: true }).setView([lat, lon], hasLiveGps ? 11 : 12);
    updateMapThemeTiles(prefix, isDark);
  } else {
    leafletInstances[prefix].setView([lat, lon], hasLiveGps ? 11 : 12);
  }

  const pinBg = hasLiveGps ? '#0284c7' : '#6366f1';
  const icon = L.divIcon({
    className: 'railsaathi-train-pin',
    html: `<div style="width:34px;height:34px;border-radius:9999px;background:${pinBg};border:3px solid #fff;box-shadow:0 4px 14px rgba(2,132,199,0.55);display:flex;align-items:center;justify-content:center;font-size:17px;">🚆</div>`,
    iconSize: [34, 34],
    iconAnchor: [17, 17],
  });

  const statusNote = hasLiveGps
    ? (loc.readable_location || data.running_status)
    : `Estimated near ${fallbackStation.station_name} (${fallbackStation.station_code}) — live train GPS ping unavailable`;

  const popupHtml = `
    <div style="min-width:180px;font-size:12px;">
      <strong>${escapeHtml(data.train_number)} ${escapeHtml(data.train_name)}</strong><br>
      <span>${escapeHtml(statusNote)}</span><br>
      ${loc && loc.speed_kmh != null ? `<span>Speed: <b>${Math.round(loc.speed_kmh)} km/h</b></span>` : ''}
    </div>
  `;

  if (leafletMarkers[prefix]) {
    leafletMarkers[prefix].setLatLng([lat, lon]).setIcon(icon).setPopupContent(popupHtml);
  } else {
    leafletMarkers[prefix] = L.marker([lat, lon], { icon })
      .addTo(leafletInstances[prefix])
      .bindPopup(popupHtml);
  }
  leafletMarkers[prefix].openPopup();

  setTimeout(() => {
    try { leafletInstances[prefix].invalidateSize(); } catch (e) {}
  }, 150);
}
