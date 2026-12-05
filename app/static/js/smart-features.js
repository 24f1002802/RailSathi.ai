/* smart-features.js — Ticket Vision Scanner, 3 AM GPS+ETA Wake-Up Alarm,
   Connecting Train Risk Calculator, Offline Schedule Dead-Reckoning, and Coach Comfort Pulse */

// ---------------------------------------------------------------------------
// 1. Offline Schedule Cache, Dead-Reckoning & PWA Registration
// ---------------------------------------------------------------------------
function initPwaAndOfflineHandlers() {
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  }
  const syncNetUi = () => {
    const banner = document.getElementById('offline-network-banner');
    if (banner) banner.classList.toggle('hidden', navigator.onLine !== false);
  };
  window.addEventListener('online', syncNetUi);
  window.addEventListener('offline', syncNetUi);
  syncNetUi();
}

function cacheTrainForOffline(data) {
  if (!data || !data.train_number) return;
  try {
    const raw = localStorage.getItem(OFFLINE_TRAINS_CACHE_KEY);
    const map = raw ? JSON.parse(raw) : {};
    map[String(data.train_number)] = {
      cachedAt: new Date().toISOString(),
      data,
    };
    const entries = Object.entries(map)
      .sort((a, b) => String(b[1]?.cachedAt || '').localeCompare(String(a[1]?.cachedAt || '')))
      .slice(0, 10);
    localStorage.setItem(OFFLINE_TRAINS_CACHE_KEY, JSON.stringify(Object.fromEntries(entries)));
  } catch (e) {}
}

function getOfflineCachedTrain(trainNumber) {
  try {
    const raw = localStorage.getItem(OFFLINE_TRAINS_CACHE_KEY);
    const map = raw ? JSON.parse(raw) : {};
    return map[String(trainNumber || '').trim()] || null;
  } catch (e) {
    return null;
  }
}

function _parseClockMinutes(str) {
  const m = String(str || '').match(/\b(\d{1,2}):(\d{2})\b/);
  if (!m) return null;
  const hh = parseInt(m[1], 10);
  const mm = parseInt(m[2], 10);
  if (hh > 23 || mm > 59) return null;
  return hh * 60 + mm;
}

function computeOfflineDeadReckoning(cachedEntry) {
  if (!cachedEntry || !cachedEntry.data) return null;
  const clone = JSON.parse(JSON.stringify(cachedEntry.data));
  const cachedMs = Date.parse(cachedEntry.cachedAt || '');
  const minsAgo = Number.isFinite(cachedMs) ? Math.max(0, Math.round((Date.now() - cachedMs) / 60000)) : 0;

  clone.data_freshness = 'ESTIMATED';
  clone.data_source = `${clone.data_source || 'Schedule'} (Offline Cache)`;
  clone._offlineMinutesAgo = minsAgo;

  const delay = Number(clone.delay_minutes || 0);
  const now = new Date();
  const nowMin = now.getHours() * 60 + now.getMinutes();

  const stations = clone.all_stations || [];
  if (stations.length) {
    let estimatedLast = null;
    let estimatedNext = null;
    for (let i = 0; i < stations.length; i++) {
      const st = stations[i];
      const baseStr = st.actual_or_estimated_departure || st.actual_or_estimated_arrival || st.scheduled_departure || st.scheduled_arrival;
      const baseMin = _parseClockMinutes(baseStr);
      if (baseMin != null) {
        const adjMin = (baseMin + (st.actual_or_estimated_arrival ? 0 : delay)) % 1440;
        const passed = Math.abs(nowMin - adjMin) < 720 ? nowMin >= adjMin : nowMin < adjMin;
        if (passed) {
          st.has_departed = true;
          estimatedLast = st;
        } else if (!estimatedNext) {
          estimatedNext = st;
        }
      }
    }
    if (estimatedLast) clone.last_reported_station = estimatedLast;
    if (estimatedNext) {
      clone.next_station = estimatedNext;
      clone.running_status = `Offline Est. • Heading to ${estimatedNext.station_name} (${estimatedNext.station_code})`;
    }
  }
  return clone;
}

// ---------------------------------------------------------------------------
// 2. Scan Physical Ticket / Platform Board (Gemini Vision -> Auto-Track)
// ---------------------------------------------------------------------------
function triggerTicketScan() {
  const input = document.getElementById('ticket-scan-file-input');
  if (!input) return;
  input.value = '';
  input.click();
}

async function handleTicketScanUpload(input) {
  const file = input?.files?.[0];
  if (!file) return;
  const statusEl = document.getElementById('ticket-scan-status');
  if (statusEl) {
    statusEl.className = 'px-4 py-2.5 rounded-2xl bg-indigo-500/10 border border-indigo-500/30 text-xs text-indigo-800 dark:text-indigo-200';
    statusEl.textContent = '📸 Scanning ticket / board with Gemini Vision...';
    statusEl.classList.remove('hidden');
  }

  const form = new FormData();
  form.append('file', file);

  try {
    const res = await fetch('/api/tickets/scan', { method: 'POST', body: form });
    const data = await res.json();
    if (!res.ok) {
      const msg = data.error || data.detail || `Scan failed (${res.status})`;
      if (statusEl) {
        statusEl.className = 'px-4 py-2.5 rounded-2xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-700 dark:text-rose-300';
        statusEl.textContent = `❌ ${msg}`;
      } else {
        alert(msg);
      }
      return;
    }

    const trainNo = String(data.train_number || '').trim();
    const toStation = String(data.to_station || '').trim();
    const fromStation = String(data.from_station || '').trim();
    const rawPnr = String(data.pnr || '').replace(/[\s-]+/g, '').trim();
    const cleanPnr = /^\d{10}$/.test(rawPnr) ? rawPnr : '';

    const provisionalRecord = {
      pnr: cleanPnr || `SCAN-${trainNo}-${Date.now().toString(36).toUpperCase()}`,
      trainNumber: trainNo,
      trainDisplay: `${trainNo}${data.train_name ? ` - ${data.train_name}` : ''}`,
      fromStation,
      toStation,
      travelDate: String(data.travel_date || '').trim(),
      travelClass: String(data.travel_class || '').trim(),
      berth: '',
      coachSeat: String(data.coach_seat || '').trim(),
      paxCount: 1,
      passengerName: String(data.passenger_name || '').trim(),
      fare: data.travel_class && typeof CLASS_FARES_INR !== 'undefined' ? (CLASS_FARES_INR[data.travel_class] || null) : null,
      status: cleanPnr ? 'CNF' : 'SCANNED',
      verifiedByRailway: Boolean(data.verified_by_railway),
      bookedAt: new Date().toISOString(),
    };

    if (
      data.is_valid_ticket_or_board === false
      || (typeof isValidTicketRecord === 'function' && !isValidTicketRecord(provisionalRecord))
    ) {
      if (statusEl) {
        statusEl.className = 'px-4 py-2.5 rounded-2xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-700 dark:text-rose-300';
        statusEl.textContent = `❌ ${data.rejection_reason || 'Scanned image lacks valid Train # or From/To railway station details. Not added to history.'}`;
      }
      return;
    }

    const saved = typeof saveBookedTicket === 'function' ? saveBookedTicket(provisionalRecord) : false;
    if (!saved) {
      if (statusEl) {
        statusEl.className = 'px-4 py-2.5 rounded-2xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-700 dark:text-rose-300';
        statusEl.textContent = '❌ Could not verify ticket details — nothing was saved to history.';
      }
      return;
    }

    if (typeof renderBookedTicketsList === 'function') renderBookedTicketsList();

    const metaParts = [provisionalRecord.coachSeat, provisionalRecord.travelDate].filter(Boolean);
    const metaSuffix = metaParts.length ? `, ${metaParts.join(' • ')}` : '';
    const verifiedBadge = provisionalRecord.verifiedByRailway ? ' (Verified)' : '';
    if (statusEl) {
      statusEl.className = 'px-4 py-2.5 rounded-2xl bg-emerald-500/15 border border-emerald-500/30 text-xs text-emerald-800 dark:text-emerald-200';
      statusEl.textContent = `✅ Scanned${verifiedBadge}: ${provisionalRecord.trainDisplay} (${provisionalRecord.fromStation} → ${provisionalRecord.toStation}${metaSuffix}) — saved to Tickets & opening Live Tracking...`;
    }

    if (typeof openTrainDetailPage === 'function') {
      const toCodeMatch = toStation.match(/\(([A-Z]{2,5})\)/);
      const targetCode = toCodeMatch ? toCodeMatch[1] : toStation;
      await openTrainDetailPage(trainNo, targetCode, { fromResults: false });
    } else if (typeof openMyTicketsView === 'function') {
      openMyTicketsView('booked');
    }
  } catch (err) {
    if (statusEl) {
      statusEl.className = 'px-4 py-2.5 rounded-2xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-700 dark:text-rose-300';
      statusEl.textContent = `❌ Scan error: ${err.message}`;
    }
  }
}

// ---------------------------------------------------------------------------
// 3. 3 AM Station Wake-Up Alarm (GPS + ETA + Spoken Alert)
// ---------------------------------------------------------------------------
let wakeAlarmIntervalId = null;

function getWakeAlarms() {
  try {
    const raw = localStorage.getItem(WAKE_ALARMS_KEY);
    const list = JSON.parse(raw || '[]');
    return Array.isArray(list) ? list : [];
  } catch (e) {
    return [];
  }
}

function saveWakeAlarms(list) {
  try {
    localStorage.setItem(WAKE_ALARMS_KEY, JSON.stringify((list || []).slice(0, 15)));
  } catch (e) {}
  updateWakeAlarmIndicators();
}

function requireProForWakeAlarm() {
  if (typeof currentEntitlement !== 'undefined' && currentEntitlement?.plan === 'pro') {
    return true;
  }
  if (typeof openSubscriptionModal === 'function') {
    openSubscriptionModal().then(() => {
      const errEl = document.getElementById('sub-payment-error');
      if (errEl) {
        errEl.textContent = '⏰ 3 AM "Wake Me Before My Station" GPS + ETA Voice Alarm is included in RailSaathi Pro. Activate Pro to unlock.';
        errEl.classList.remove('hidden');
      }
    });
  }
  return false;
}

function updateWakeAlarmIndicators() {
  const isPro = typeof currentEntitlement !== 'undefined' && currentEntitlement?.plan === 'pro';
  const active = getWakeAlarms().filter((a) => a.enabled);
  const subEl = document.getElementById('home-wake-alarm-sub');
  if (subEl) {
    if (!isPro) {
      subEl.textContent = 'Pro Feature · GPS + ETA voice alert in your language';
    } else {
      subEl.textContent = active.length
        ? `${active.length} active alarm${active.length === 1 ? '' : 's'} (${active[0].trainNumber} → ${active[0].stationCode})`
        : 'Pro Active · Tap to arm 3 AM station alarm';
    }
  }
  const btnEl = document.getElementById('home-wake-alarm-btn');
  if (btnEl) {
    btnEl.innerHTML = !isPro
      ? '<span>Unlock with Pro</span><span aria-hidden="true">→</span>'
      : active.length
        ? `<span>${active.length} Alarm Active</span><span aria-hidden="true">→</span>`
        : '<span>Set Wake Alarm</span><span aria-hidden="true">→</span>';
  }
  syncTrainWakeAlarmButton();
}

function openWakeAlarmModal() {
  if (!requireProForWakeAlarm()) return;
  const td = currentTrainPageData;
  const trIn = document.getElementById('wake-train-input');
  const stIn = document.getElementById('wake-station-input');
  if (td) {
    if (trIn && !trIn.value) trIn.value = td.train_number || '';
    if (stIn && !stIn.value && td.target_station?.station_code) stIn.value = td.target_station.station_code;
  }
  renderWakeAlarmsList();
  showPage('wake-alarm', { pushHash: false });
}

function saveManualWakeAlarm() {
  if (!requireProForWakeAlarm()) return;
  const trainNumber = (document.getElementById('wake-train-input')?.value || '').trim();
  const stationCode = (document.getElementById('wake-station-input')?.value || '').trim().toUpperCase();
  const thresholdMin = Number(document.getElementById('wake-threshold-select')?.value || 15);
  if (!/^\d{4,5}$/.test(trainNumber) || !stationCode) {
    alert('Enter a valid 4-5 digit Train # and Station code.');
    return;
  }
  upsertWakeAlarm({
    trainNumber,
    stationCode,
    stationName: stationCode,
    thresholdMin,
    thresholdKm: thresholdMin === 10 ? 8 : (thresholdMin === 25 ? 20 : 10),
  });
  renderWakeAlarmsList();
}

function upsertWakeAlarm(alarm) {
  const list = getWakeAlarms().filter(
    (a) => !(a.trainNumber === alarm.trainNumber && a.stationCode.toUpperCase() === alarm.stationCode.toUpperCase())
  );
  list.unshift({
    id: `${alarm.trainNumber}-${alarm.stationCode.toUpperCase()}`,
    trainNumber: alarm.trainNumber,
    stationCode: alarm.stationCode.toUpperCase(),
    stationName: alarm.stationName || alarm.stationCode.toUpperCase(),
    thresholdMin: alarm.thresholdMin || 15,
    thresholdKm: alarm.thresholdKm || 10,
    enabled: true,
    triggered: false,
    createdAt: new Date().toISOString(),
  });
  saveWakeAlarms(list);
  ensureWakeAlarmTicker();
  if (typeof Notification !== 'undefined' && Notification.permission === 'default') {
    Notification.requestPermission().catch(() => {});
  }
}

function removeWakeAlarm(id) {
  saveWakeAlarms(getWakeAlarms().filter((a) => a.id !== id));
  renderWakeAlarmsList();
}

function toggleCurrentTrainWakeAlarm() {
  if (!requireProForWakeAlarm()) return;
  const td = currentTrainPageData;
  if (!td || !td.target_station) {
    openWakeAlarmModal();
    return;
  }
  const code = String(td.target_station.station_code || '').toUpperCase();
  const existing = getWakeAlarms().find((a) => a.trainNumber === td.train_number && a.stationCode === code && a.enabled);
  if (existing) {
    removeWakeAlarm(existing.id);
  } else {
    upsertWakeAlarm({
      trainNumber: td.train_number,
      stationCode: code,
      stationName: td.target_station.station_name || code,
      thresholdMin: 15,
      thresholdKm: 10,
    });
  }
  syncTrainWakeAlarmButton();
}

function toggleTicketWakeAlarm(trainNumber, stationRaw) {
  if (!requireProForWakeAlarm()) return;
  const match = String(stationRaw || '').match(/\(([A-Z]{2,5})\)/);
  const code = (match ? match[1] : String(stationRaw || '')).trim().toUpperCase();
  if (!/^\d{4,5}$/.test(String(trainNumber || '')) || !code) {
    openWakeAlarmModal();
    return;
  }
  const existing = getWakeAlarms().find((a) => a.trainNumber === trainNumber && a.stationCode === code && a.enabled);
  if (existing) {
    removeWakeAlarm(existing.id);
  } else {
    upsertWakeAlarm({ trainNumber, stationCode: code, stationName: stationRaw, thresholdMin: 15, thresholdKm: 10 });
  }
  if (typeof renderBookedTicketsList === 'function') renderBookedTicketsList();
}

function syncTrainWakeAlarmButton() {
  const btn = document.getElementById('td-wake-alarm-btn');
  if (!btn || !currentTrainPageData) return;
  const isPro = typeof currentEntitlement !== 'undefined' && currentEntitlement?.plan === 'pro';
  const code = String(currentTrainPageData.target_station?.station_code || '').toUpperCase();
  const active = isPro && code && getWakeAlarms().some((a) => a.trainNumber === currentTrainPageData.train_number && a.stationCode === code && a.enabled);
  btn.textContent = !isPro
    ? '⏰ 3 AM Wake Alarm (PRO)'
    : active
      ? `🔔 Wake Alarm Active for ${code} (Tap to Cancel)`
      : '⏰ Set 15m / 10km Wake-Up Alarm';
  btn.className = active
    ? 'flex-1 py-2 px-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold transition shadow-sm'
    : 'flex-1 py-2 px-3 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 text-rose-700 dark:text-rose-200 border border-rose-500/30 text-xs font-bold transition';
}

function renderWakeAlarmsList() {
  const container = document.getElementById('wake-alarms-list');
  if (!container) return;
  const list = getWakeAlarms();
  if (!list.length) {
    container.innerHTML = '<div class="text-xs text-slate-500 py-4 text-center">No active wake-up alarms. Set one above or directly on any tracked train/ticket!</div>';
    return;
  }
  container.innerHTML = list.map((a) => `
    <div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs">
      <div>
        <div class="font-bold text-slate-900 dark:text-white">
          ⏰ Train ${escapeHtml(a.trainNumber)} → ${escapeHtml(a.stationName)} (${escapeHtml(a.stationCode)})
        </div>
        <div class="text-[11px] text-slate-500 dark:text-slate-400">
          Alert ${a.thresholdMin} min / ${a.thresholdKm} km before arrival • ${a.triggered ? 'Triggered ✅' : 'Armed 🛰️'}
        </div>
      </div>
      <div class="flex items-center gap-1.5">
        <button type="button" data-alarm-id="${escapeHtml(a.id)}" onclick="testWakeAlarmById(this.dataset.alarmId)"
          class="px-2.5 py-1 rounded-lg bg-sky-500/15 text-sky-700 dark:text-sky-300 font-semibold">Test</button>
        <button type="button" data-alarm-id="${escapeHtml(a.id)}" onclick="removeWakeAlarm(this.dataset.alarmId)"
          class="px-2.5 py-1 rounded-lg bg-rose-500/15 text-rose-700 dark:text-rose-300 font-semibold">Remove</button>
      </div>
    </div>
  `).join('');
}

function testWakeAlarmById(alarmId) {
  const alarm = getWakeAlarms().find((a) => a.id === alarmId);
  if (alarm) triggerWakeAlarmAlert(alarm, true);
}

function _playWakeChime() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    [587.33, 783.99, 1046.5].forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.15, ctx.currentTime + idx * 0.18);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + idx * 0.18 + 0.35);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + idx * 0.18);
      osc.stop(ctx.currentTime + idx * 0.18 + 0.36);
    });
  } catch (e) {}
}

async function triggerWakeAlarmAlert(alarm, isTest = false) {
  if (!requireProForWakeAlarm()) return;
  _playWakeChime();
  const lang = typeof currentAppLang !== 'undefined' ? currentAppLang : 'en';
  const stationLabel = alarm.stationName || alarm.stationCode || 'your destination';
  const msgByLang = {
    hi: `जाग जाइए! ट्रेन ${alarm.trainNumber} स्टेशन ${stationLabel} के करीब पहुँच रही है।`,
    hinglish: `Wake up! Train ${alarm.trainNumber} abhi ${stationLabel} station pahunchne wali hai.`,
  };
  const spokenText = msgByLang[lang] || `Wake up! Train ${alarm.trainNumber} is approaching ${stationLabel}. Please prepare to get off.`;

  if (typeof Notification !== 'undefined' && Notification.permission === 'granted') {
    try { new Notification(`⏰ RailSaathi Wake-Up Alert`, { body: spokenText }); } catch (e) {}
  }

  let playedSarvam = false;
  try {
    const res = await fetch('/api/voice/tts', {
      method: 'POST',
      headers: typeof getAuthHeaders === 'function' ? getAuthHeaders({ 'Content-Type': 'application/json' }) : { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        text: spokenText,
        language_code: (typeof APP_LANG_TO_BCP47 !== 'undefined' && APP_LANG_TO_BCP47[lang]) || 'en-IN',
      }),
    });
    if (res.ok) {
      const data = await res.json();
      if (data.audio_base64) {
        const audio = new Audio(`data:audio/wav;base64,${data.audio_base64}`);
        audio.play().catch(() => {});
        playedSarvam = true;
      }
    }
  } catch (e) {}

  if (!playedSarvam && typeof speakWithBrowserFallback === 'function') {
    speakWithBrowserFallback(spokenText, (typeof APP_LANG_TO_BCP47 !== 'undefined' && APP_LANG_TO_BCP47[lang]) || 'en-IN');
  }
  if (isTest) {
    alert(`⏰ ${spokenText}`);
  }
}

async function checkWakeAlarmsTick() {
  const list = getWakeAlarms();
  const armed = list.filter((a) => a.enabled && !a.triggered);
  if (!armed.length || navigator.onLine === false) return;

  for (const alarm of armed) {
    try {
      const res = await fetch(`/api/trains/${encodeURIComponent(alarm.trainNumber)}/live?station=${encodeURIComponent(alarm.stationCode)}`);
      if (!res.ok) continue;
      const td = await res.json();
      const ts = td.target_station;
      if (!ts) continue;

      const etaMin = _parseClockMinutes(ts.expected_arrival);
      const now = new Date();
      const nowMin = now.getHours() * 60 + now.getMinutes();
      let minsLeft = null;
      if (etaMin != null) {
        minsLeft = etaMin - nowMin;
        if (minsLeft < -720) minsLeft += 1440;
      }
      const distLeft = ts.distance_remaining_km != null ? Number(ts.distance_remaining_km) : null;
      const shouldFire = Boolean(
        ts.has_arrived
        || (ts.stations_remaining_count <= 1 && (minsLeft == null || minsLeft <= alarm.thresholdMin))
        || (minsLeft != null && minsLeft >= 0 && minsLeft <= alarm.thresholdMin)
        || (distLeft != null && distLeft <= alarm.thresholdKm)
      );
      if (shouldFire) {
        alarm.triggered = true;
        saveWakeAlarms(list);
        renderWakeAlarmsList();
        await triggerWakeAlarmAlert(alarm, true);
      }
    } catch (e) {}
  }
}

function ensureWakeAlarmTicker() {
  if (wakeAlarmIntervalId) return;
  const isPro = typeof currentEntitlement !== 'undefined' && currentEntitlement?.plan === 'pro';
  if (isPro && getWakeAlarms().some((a) => a.enabled && !a.triggered)) {
    wakeAlarmIntervalId = setInterval(checkWakeAlarmsTick, 25000);
  }
}

// ---------------------------------------------------------------------------
// 4. Live Crowd-Sourced Coach Comfort Pulse
// ---------------------------------------------------------------------------
async function loadCoachPulse(trainNumber) {
  const container = document.getElementById('td-coach-pulse-list');
  if (!container || !/^\d{4,5}$/.test(String(trainNumber || ''))) return;
  try {
    const res = await fetch(`/api/trains/${encodeURIComponent(trainNumber)}/coach-pulse`);
    if (!res.ok) return;
    const data = await res.json();
    renderCoachPulseList(data);
  } catch (e) {}
}

async function submitCoachPulseQuick(crowdLevel) {
  const trainNumber = currentTrainPageData?.train_number;
  if (!/^\d{4,5}$/.test(String(trainNumber || ''))) return;
  const coach = document.getElementById('pulse-coach-select')?.value || 'B2';
  const acStatus = document.getElementById('pulse-ac-select')?.value || 'ok';
  const waterStatus = document.getElementById('pulse-water-select')?.value || 'ok';

  try {
    const res = await fetch(`/api/trains/${encodeURIComponent(trainNumber)}/coach-pulse`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ coach, crowd_level: crowdLevel, ac_status: acStatus, water_status: waterStatus }),
    });
    if (!res.ok) return;
    const data = await res.json();
    renderCoachPulseList(data);
  } catch (e) {}
}

function renderCoachPulseList(data) {
  const container = document.getElementById('td-coach-pulse-list');
  if (!container) return;
  const coaches = data?.coaches || [];
  if (!coaches.length) {
    container.innerHTML = '<div class="text-[11px] text-slate-500">No coach reports yet — tap above to help boarding passengers!</div>';
    return;
  }
  container.innerHTML = coaches.slice(0, 6).map((c) => {
    const crowdBadge = c.dominant_crowd === 'low'
      ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
      : c.dominant_crowd === 'medium'
        ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300'
        : 'bg-rose-500/15 text-rose-700 dark:text-rose-300';
    return `
      <div class="px-2.5 py-1.5 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2 text-[11px]">
        <div class="flex items-center gap-1.5">
          <span class="font-mono font-bold text-slate-900 dark:text-white">${escapeHtml(c.coach)}</span>
          <span class="px-1.5 py-0.5 rounded font-semibold ${crowdBadge}">${escapeHtml(c.dominant_crowd.toUpperCase())}</span>
        </div>
        <div class="text-slate-500 dark:text-slate-400">
          AC: <strong>${escapeHtml(c.ac_status)}</strong> • Water: <strong>${escapeHtml(c.water_status)}</strong> • ${c.reports_count} report${c.reports_count === 1 ? '' : 's'}
        </div>
      </div>
    `;
  }).join('');
}
