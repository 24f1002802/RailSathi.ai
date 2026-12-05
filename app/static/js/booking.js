/* booking.js — Ticket Booking Flow with Pre-Confirmation Summary & Saved PNR Tickets */

const CLASS_FARES_INR = {
  '2S': 180,
  SL: 420,
  CC: 680,
  '3A': 1150,
  '2A': 1680,
  '1A': 2850,
};

const CLASS_COACH_PREFIX = {
  '2S': 'D',
  SL: 'S',
  CC: 'C',
  '3A': 'B',
  '2A': 'A',
  '1A': 'H',
};

let ticketHistoryTab = 'booked';
const ticketLiveStatusCache = new Map(); // trainKey -> { fetchedAt, data, error }
const TICKET_LIVE_TTL_MS = 60000;

function _extractStationCode(text) {
  if (!text) return '';
  const raw = String(text).trim();
  const paren = raw.match(/\(([A-Za-z]{2,5})\)/);
  if (paren) return paren[1].toUpperCase();
  if (/^[A-Za-z]{2,5}$/.test(raw)) return raw.toUpperCase();
  return '';
}

function _buildTrainPrefill(td) {
  if (!td) return {};
  return {
    train_number: td.train_number,
    train_name: td.train_name,
    from_station: td.journey_overview?.origin_station_name
      ? `${td.journey_overview.origin_station_name} (${td.journey_overview.origin_station_code || ''})`
      : '',
    to_station: td.target_station
      ? `${td.target_station.station_name} (${td.target_station.station_code})`
      : (td.journey_overview?.destination_station_name
        ? `${td.journey_overview.destination_station_name} (${td.journey_overview.destination_station_code || ''})`
        : ''),
  };
}

function bookCurrentSearchedTrain() {
  openTicketBookingModal(_buildTrainPrefill(currentTrainPageData));
}

function bookCurrentVoiceTrain() {
  openTicketBookingModal(_buildTrainPrefill(currentVoiceTrainData));
}

function openMyTicketsView(tab = 'booked') {
  const view = document.getElementById('booking-modal');
  if (!view) return;
  showPage('booking', { pushHash: false });

  const subEl = document.getElementById('bk-header-subtitle');
  const titleEl = document.getElementById('bk-header-title');
  if (subEl) subEl.textContent = 'My Tickets';
  if (titleEl) titleEl.textContent = '🎫 Booked & Ticket History';

  document.getElementById('bk-booking-flow')?.classList.add('hidden');
  document.getElementById('bk-tickets-history-panel')?.classList.remove('hidden');
  setTicketHistoryTab(tab === 'history' ? 'history' : 'booked');
  autoFetchBookedTicketsStatus(false);
}

function setTicketHistoryTab(tab) {
  ticketHistoryTab = tab === 'history' ? 'history' : 'booked';
  const bookedBtn = document.getElementById('bk-tab-booked');
  const historyBtn = document.getElementById('bk-tab-history');
  if (bookedBtn) {
    bookedBtn.className = ticketHistoryTab === 'booked'
      ? 'px-4 py-1.5 rounded-lg font-bold bg-emerald-600 text-white shadow-sm transition'
      : 'px-4 py-1.5 rounded-lg font-semibold text-slate-600 dark:text-slate-300 transition';
  }
  if (historyBtn) {
    historyBtn.className = ticketHistoryTab === 'history'
      ? 'px-4 py-1.5 rounded-lg font-bold bg-sky-600 text-white shadow-sm transition'
      : 'px-4 py-1.5 rounded-lg font-semibold text-slate-600 dark:text-slate-300 transition';
  }
  renderBookedTicketsList();
}

function openTicketBookingModal(prefill = {}) {
  const view = document.getElementById('booking-modal');
  if (!view) return;
  showPage('booking', { pushHash: false });

  const subEl = document.getElementById('bk-header-subtitle');
  const titleEl = document.getElementById('bk-header-title');
  if (subEl) subEl.textContent = 'Express Ticket Booking';
  if (titleEl) titleEl.textContent = '🎫 Book Selected Train Ticket';

  document.getElementById('bk-booking-flow')?.classList.remove('hidden');
  document.getElementById('bk-tickets-history-panel')?.classList.add('hidden');

  const td = currentTrainPageData || currentVoiceTrainData;
  const fromEl = document.getElementById('bk-from-input');
  const toEl = document.getElementById('bk-to-input');
  const trainEl = document.getElementById('bk-train-input');
  const dateEl = document.getElementById('bk-date-input');
  const classEl = document.getElementById('bk-class-select');
  const nameEl = document.getElementById('bk-pax-name');
  const ageEl = document.getElementById('bk-pax-age');
  const phoneEl = document.getElementById('bk-pax-phone');

  const defaultFrom = prefill.from_station
    || (currentBetweenResponse ? `${currentBetweenResponse.from_station_name} (${currentBetweenResponse.from_station_code})` : '')
    || (td?.journey_overview?.origin_station_name ? `${td.journey_overview.origin_station_name} (${td.journey_overview.origin_station_code || ''})` : '');
  const defaultTo = prefill.to_station
    || (currentBetweenResponse ? `${currentBetweenResponse.to_station_name} (${currentBetweenResponse.to_station_code})` : '')
    || (td?.target_station ? `${td.target_station.station_name} (${td.target_station.station_code})` : '')
    || (td?.journey_overview?.destination_station_name ? `${td.journey_overview.destination_station_name} (${td.journey_overview.destination_station_code || ''})` : '');
  const defaultTrain = prefill.train_number
    ? (prefill.train_name ? `${prefill.train_number} - ${prefill.train_name}` : prefill.train_number)
    : (td ? `${td.train_number} - ${td.train_name}` : '');

  if (defaultFrom) fromEl.value = defaultFrom;
  if (defaultTo) toEl.value = defaultTo;
  if (defaultTrain) trainEl.value = defaultTrain;

  dateEl.value = prefill.travel_date || resolvePresetDate('today');
  if (prefill.travel_class && CLASS_FARES_INR[prefill.travel_class]) {
    classEl.value = prefill.travel_class;
  }
  if (prefill.passenger_name) {
    nameEl.value = prefill.passenger_name;
  } else if (currentEntitlement?.user?.name && !nameEl.value) {
    nameEl.value = currentEntitlement.user.name;
  }
  if (!ageEl.value) ageEl.value = '26';
  if (!phoneEl.value) phoneEl.value = '';

  document.getElementById('bk-form-step').classList.remove('hidden');
  document.getElementById('bk-confirm-step').classList.add('hidden');
  document.getElementById('bk-success-box').classList.add('hidden');
  updateBookingFarePreview();
  renderBookedTicketsList();
}

function closeTicketBookingModal() {
  if (typeof returnFromPanelPage === 'function') {
    returnFromPanelPage();
  } else {
    document.getElementById('booking-modal')?.classList.add('hidden');
  }
}

function updateBookingFarePreview() {
  const cls = document.getElementById('bk-class-select')?.value || '3A';
  const paxCount = Math.max(1, Math.min(6, parseInt(document.getElementById('bk-pax-count')?.value || '1', 10) || 1));
  const unitFare = CLASS_FARES_INR[cls] || 1150;
  const total = unitFare * paxCount;
  const el = document.getElementById('bk-fare-preview');
  if (el) el.textContent = `₹${total} (${cls} × ${paxCount})`;
}

function reviewBookingBeforeConfirm() {
  const fromSt = (document.getElementById('bk-from-input')?.value || '').trim();
  const toSt = (document.getElementById('bk-to-input')?.value || '').trim();
  const trainVal = (document.getElementById('bk-train-input')?.value || '').trim();
  const dateVal = (document.getElementById('bk-date-input')?.value || '').trim();
  const cls = document.getElementById('bk-class-select')?.value || '3A';
  const paxName = (document.getElementById('bk-pax-name')?.value || '').trim();
  const paxAge = (document.getElementById('bk-pax-age')?.value || '').trim();
  const berth = document.getElementById('bk-berth-select')?.value || 'Lower';
  const paxCount = Math.max(1, Math.min(6, parseInt(document.getElementById('bk-pax-count')?.value || '1', 10) || 1));

  if (!fromSt || !toSt || !trainVal || !dateVal || !paxName) {
    alert('Please fill From Station, To Station, Train, Journey Date, and Passenger Name before continuing.');
    return;
  }

  const totalFare = (CLASS_FARES_INR[cls] || 1150) * paxCount;
  const summaryEl = document.getElementById('bk-confirm-summary');
  summaryEl.innerHTML = `
    <div class="grid grid-cols-2 gap-2 text-xs">
      <div><span class="text-slate-500 block">Train</span><strong class="text-slate-900 dark:text-white">${escapeHtml(trainVal)}</strong></div>
      <div><span class="text-slate-500 block">Journey Date</span><strong class="text-slate-900 dark:text-white">${escapeHtml(dateVal)}</strong></div>
      <div><span class="text-slate-500 block">Route</span><strong class="text-slate-900 dark:text-white">${escapeHtml(fromSt)} → ${escapeHtml(toSt)}</strong></div>
      <div><span class="text-slate-500 block">Class &amp; Berth</span><strong class="text-slate-900 dark:text-white">${escapeHtml(cls)} • ${escapeHtml(berth)}</strong></div>
      <div><span class="text-slate-500 block">Passenger</span><strong class="text-slate-900 dark:text-white">${escapeHtml(paxName)} (${escapeHtml(paxAge || 'Adult')}) × ${paxCount}</strong></div>
      <div><span class="text-slate-500 block">Total Fare</span><strong class="text-emerald-600 dark:text-emerald-400 text-sm">₹${totalFare}</strong></div>
    </div>
  `;

  document.getElementById('bk-form-step').classList.add('hidden');
  document.getElementById('bk-confirm-step').classList.remove('hidden');
}

function backToEditBooking() {
  document.getElementById('bk-confirm-step').classList.add('hidden');
  document.getElementById('bk-form-step').classList.remove('hidden');
}

const IRCTC_BOOKING_URL = 'https://www.irctc.co.in/nget/train-search';

function proceedToIrctcBooking() {
  confirmTicketBooking();
}

function confirmTicketBooking() {
  const fromSt = (document.getElementById('bk-from-input')?.value || '').trim();
  const toSt = (document.getElementById('bk-to-input')?.value || '').trim();
  const trainVal = (document.getElementById('bk-train-input')?.value || '').trim();
  const dateVal = (document.getElementById('bk-date-input')?.value || '').trim();
  const cls = document.getElementById('bk-class-select')?.value || '3A';
  const paxName = (document.getElementById('bk-pax-name')?.value || '').trim() || 'Passenger';
  const paxAge = (document.getElementById('bk-pax-age')?.value || '').trim();
  const phone = (document.getElementById('bk-pax-phone')?.value || '').trim();
  const berth = document.getElementById('bk-berth-select')?.value || 'Lower';
  const paxCount = Math.max(1, Math.min(6, parseInt(document.getElementById('bk-pax-count')?.value || '1', 10) || 1));

  if (!fromSt || !toSt || !trainVal) {
    alert('Please select or enter From Station, To Station, and Train before opening IRCTC.');
    return;
  }

  const trainNumMatch = trainVal.match(/\b(\d{4,5})\b/);
  const trainNumber = trainNumMatch ? trainNumMatch[1] : trainVal;
  const refId = `IRCTC-${Math.floor(100000 + Math.random() * 899999)}`;
  const fare = (CLASS_FARES_INR[cls] || 1150) * paxCount;

  const summaryText = `Train: ${trainVal} | From: ${fromSt} | To: ${toSt} | Date: ${dateVal || 'Flexible'} | Class: ${cls} (${berth}) | Passengers: ${paxCount}`;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(summaryText).catch(() => {});
    }
  } catch (e) {}

  window.open(IRCTC_BOOKING_URL, '_blank', 'noopener,noreferrer');

  const ticket = {
    pnr: refId,
    trainNumber,
    trainDisplay: trainVal,
    fromStation: fromSt,
    toStation: toSt,
    travelDate: dateVal || resolvePresetDate('today'),
    travelClass: cls,
    berth,
    coach: 'IRCTC',
    seat: cls,
    coachSeat: `IRCTC (${cls})`,
    passengerName: paxName,
    passengerAge: paxAge,
    passengerCount: paxCount,
    phone,
    fare,
    status: 'IRCTC',
    bookedAt: new Date().toISOString(),
  };

  saveBookedTicket(ticket);

  document.getElementById('bk-form-step')?.classList.add('hidden');
  document.getElementById('bk-confirm-step')?.classList.add('hidden');
  const successBox = document.getElementById('bk-success-box');
  successBox.classList.remove('hidden');
  successBox.innerHTML = `
    <div class="space-y-2.5">
      <div class="font-bold text-emerald-700 dark:text-emerald-300">🎫 Redirected to Official IRCTC Portal &amp; Saved to Your Tickets</div>
      <div class="text-xs text-slate-700 dark:text-slate-200">
        ${escapeHtml(trainVal)} • ${escapeHtml(fromSt)} → ${escapeHtml(toSt)} (${escapeHtml(ticket.travelDate)})<br>
        Class: <strong>${escapeHtml(cls)}</strong> (${escapeHtml(berth)}) • Trip summary copied to clipboard for quick reference.
      </div>
      <div class="flex flex-wrap gap-2 pt-1">
        <a href="${IRCTC_BOOKING_URL}" target="_blank" rel="noopener noreferrer"
          class="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold inline-flex items-center gap-1">
          Open IRCTC Website ↗
        </a>
        <button type="button" onclick="openTicketBookingModal()"
          class="px-3 py-1.5 rounded-lg bg-slate-200 dark:bg-slate-800 text-slate-800 dark:text-white text-xs font-semibold">
          Book Another Train
        </button>
      </div>
    </div>
  `;

  // Automatically reveal Booked & Ticket History below confirmation + auto-fetch live status
  const subEl = document.getElementById('bk-header-subtitle');
  const titleEl = document.getElementById('bk-header-title');
  if (subEl) subEl.textContent = 'My Tickets & Booking';
  if (titleEl) titleEl.textContent = '🎫 Booked & Ticket History';
  document.getElementById('bk-tickets-history-panel')?.classList.remove('hidden');
  setTicketHistoryTab('booked');
  autoFetchBookedTicketsStatus(false);
}

function _isHistoryTicket(ticket) {
  if (!ticket) return false;
  if (ticket.status === 'CANCELLED' || ticket.status === 'COMPLETED') return true;
  const todayIso = resolvePresetDate('today');
  return Boolean(ticket.travelDate && todayIso && ticket.travelDate < todayIso);
}

function promptConfirmIrctcPnr(oldRef) {
  const newPnr = window.prompt('Enter your 10-digit IRCTC PNR number (leave blank to mark Confirmed):', /^\d{10}$/.test(oldRef) ? oldRef : '');
  if (newPnr === null) return;
  const cleanedPnr = newPnr.trim();
  const coachSeat = window.prompt('Enter Coach / Seat (optional, e.g. B2 / 34):', '');
  const patch = { status: 'CNF', confirmedAt: new Date().toISOString() };
  if (/^\d{10}$/.test(cleanedPnr)) patch.pnr = cleanedPnr;
  if (coachSeat && coachSeat.trim()) patch.coachSeat = coachSeat.trim();
  updateBookedTicket(oldRef, patch);
  renderBookedTicketsList();
}

async function autoFetchBookedTicketsStatus(force = false) {
  const tickets = getBookedTickets().filter((t) => !_isHistoryTicket(t) && /^\d{4,5}$/.test(String(t.trainNumber || '')));
  if (!tickets.length) return;

  const btn = document.getElementById('bk-autofetch-btn');
  if (btn) {
    btn.disabled = true;
    btn.textContent = '◌ Fetching...';
  }

  try {
    const uniqueTargets = new Map();
    tickets.forEach((t) => {
      const toCode = _extractStationCode(t.toStation);
      const cacheKey = `${t.trainNumber}:${toCode}`;
      if (!uniqueTargets.has(cacheKey)) {
        uniqueTargets.set(cacheKey, { trainNumber: t.trainNumber, toCode });
      }
    });

    await Promise.all(Array.from(uniqueTargets.entries()).map(async ([cacheKey, { trainNumber, toCode }]) => {
      const existing = ticketLiveStatusCache.get(cacheKey);
      if (!force && existing && (Date.now() - existing.fetchedAt) < TICKET_LIVE_TTL_MS) {
        return;
      }
      try {
        const q = toCode ? `?station=${encodeURIComponent(toCode)}` : '';
        const res = await fetch(`/api/trains/${encodeURIComponent(trainNumber)}/live${q}`);
        const data = await res.json();
        if (!res.ok) {
          ticketLiveStatusCache.set(cacheKey, {
            fetchedAt: Date.now(),
            data: null,
            error: data.error || `Status HTTP ${res.status}`,
          });
        } else {
          ticketLiveStatusCache.set(cacheKey, { fetchedAt: Date.now(), data, error: null });
        }
      } catch (err) {
        ticketLiveStatusCache.set(cacheKey, { fetchedAt: Date.now(), data: null, error: 'Offline / network unavailable' });
      }
    }));
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = '↻ Auto-Fetch Live';
    }
    renderBookedTicketsList();
  }
}

function _formatTicketLiveBadge(t) {
  if (!/^\d{4,5}$/.test(String(t.trainNumber || ''))) return '';
  const toCode = _extractStationCode(t.toStation);
  const entry = ticketLiveStatusCache.get(`${t.trainNumber}:${toCode}`);
  if (!entry) {
    return '<div class="text-[11px] text-slate-400 mt-1">⏳ Checking live train status...</div>';
  }
  if (entry.error || !entry.data) {
    return `<div class="text-[11px] text-amber-600 dark:text-amber-400 mt-1">📡 ${escapeHtml(entry.error || 'Live status unavailable')}</div>`;
  }
  const d = entry.data;
  const etaPart = d.target_station?.expected_arrival
    ? ` • ETA ${d.target_station.station_code}: ${d.target_station.expected_arrival}${d.target_station.platform ? ` (PF ${d.target_station.platform})` : ''}`
    : (d.next_station ? ` • Next: ${d.next_station.station_name}` : '');
  return `<div class="text-[11px] font-medium text-emerald-700 dark:text-emerald-300 mt-1">🛰️ ${escapeHtml(d.running_status)}${escapeHtml(etaPart)}</div>`;
}

function renderBookedTicketsList() {
  const container = document.getElementById('bk-saved-tickets');
  if (!container) return;
  const allTickets = getBookedTickets();
  const bookedList = allTickets.filter((t) => !_isHistoryTicket(t));
  const historyList = allTickets.filter((t) => _isHistoryTicket(t));

  const bookedBtn = document.getElementById('bk-tab-booked');
  const historyBtn = document.getElementById('bk-tab-history');
  if (bookedBtn) bookedBtn.textContent = `🎫 Booked (${bookedList.length})`;
  if (historyBtn) historyBtn.textContent = `🕒 History (${historyList.length})`;

  const filtered = ticketHistoryTab === 'history' ? historyList : bookedList;

  if (!filtered.length) {
    const emptyMsg = ticketHistoryTab === 'history'
      ? 'No past or cancelled tickets in your history yet.'
      : 'No active booked tickets yet. Search any train to select and book on IRCTC.';
    container.innerHTML = `
      <div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-center space-y-2">
        <p class="text-xs text-slate-500 dark:text-slate-400">${escapeHtml(emptyMsg)}</p>
        ${ticketHistoryTab === 'booked' ? '<button type="button" onclick="navigateTo(\'home\')" class="px-3.5 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold">🔍 Search Trains</button>' : ''}
      </div>
    `;
    return;
  }

  container.innerHTML = filtered.map((t) => {
    const isCancelled = t.status === 'CANCELLED';
    const isIrctc = t.status === 'IRCTC';
    const isScanned = t.status === 'SCANNED';
    const isPast = !isCancelled && _isHistoryTicket(t);
    const statusLabel = isCancelled ? 'CANCELLED' : (isPast ? 'COMPLETED' : (isIrctc ? 'IRCTC' : (isScanned ? 'SCANNED' : 'CNF')));
    const statusCls = isCancelled
      ? 'bg-rose-500/15 text-rose-700 dark:text-rose-300'
      : isPast
        ? 'bg-slate-500/15 text-slate-700 dark:text-slate-300'
        : isIrctc
          ? 'bg-sky-500/15 text-sky-700 dark:text-sky-300'
          : isScanned
            ? 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300'
            : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300';
    const toCode = _extractStationCode(t.toStation);
    const liveInfoHtml = (!isCancelled && !isPast) ? _formatTicketLiveBadge(t) : '';
    const refText = /^\d{10}$/.test(String(t.pnr || '')) ? `PNR ${t.pnr}` : (isScanned ? 'Scanned Ticket' : String(t.pnr || ''));
    const detailExtras = [t.travelDate, t.travelClass, t.coachSeat, t.passengerName].filter(Boolean).map((v) => escapeHtml(v)).join(' • ');

    return `
    <div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs">
      <div class="min-w-0 flex-1">
        <div class="font-bold text-slate-900 dark:text-white">
          <span class="px-1.5 py-0.5 rounded ${statusCls} font-mono text-[10px]">${statusLabel}</span>
          ${escapeHtml(refText)} • ${escapeHtml(t.trainDisplay || t.trainNumber)}
        </div>
        <div class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
          ${escapeHtml(t.fromStation)} → ${escapeHtml(t.toStation)}${detailExtras ? ` (${detailExtras})` : ''}
        </div>
        ${liveInfoHtml}
      </div>
      <div class="flex flex-wrap items-center gap-1.5">
        ${!isCancelled && !isPast ? `
        ${/^\d{4,5}$/.test(String(t.trainNumber || '')) ? `<button type="button" onclick="openTrainDetailPage('${escapeHtml(t.trainNumber)}', '${escapeHtml(toCode)}')" class="px-2.5 py-1 rounded-lg bg-indigo-500/15 hover:bg-indigo-500/25 text-indigo-700 dark:text-indigo-300 border border-indigo-500/30 text-[11px] font-semibold">Live Map</button><button type="button" onclick="toggleTicketWakeAlarm('${escapeHtml(t.trainNumber)}', '${escapeHtml(toCode || t.toStation)}')" class="px-2 py-1 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 text-rose-700 dark:text-rose-300 border border-rose-500/30 text-[11px] font-semibold">${typeof currentEntitlement !== 'undefined' && currentEntitlement?.plan === 'pro' ? '⏰ Alarm' : '⏰ Alarm PRO'}</button>` : ''}
        ${isIrctc ? `<button type="button" onclick="promptConfirmIrctcPnr('${escapeHtml(t.pnr)}')" class="px-2.5 py-1 rounded-lg bg-amber-500/15 hover:bg-amber-500/25 text-amber-800 dark:text-amber-300 border border-amber-500/30 text-[11px] font-semibold">Add PNR</button>` : ''}
        <a href="${IRCTC_BOOKING_URL}" target="_blank" rel="noopener noreferrer"
          class="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-[11px] font-semibold">
          IRCTC ↗
        </a>
        <button type="button" onclick="cancelBookedTicket('${escapeHtml(t.pnr)}'); renderBookedTicketsList();"
          class="px-2 py-1 rounded-lg bg-rose-500/15 text-rose-700 dark:text-rose-300 text-[11px] font-semibold">
          Cancel
        </button>
        ` : `
        <button type="button" onclick="removeBookedTicket('${escapeHtml(t.pnr)}'); renderBookedTicketsList();"
          class="px-2 py-1 rounded-lg bg-slate-200 dark:bg-slate-800 text-slate-600 dark:text-slate-300 text-[11px] font-semibold">
          Remove
        </button>
        `}
      </div>
    </div>
  `;
  }).join('');
}

window.addEventListener('focus', () => {
  if (typeof currentPage !== 'undefined' && currentPage === 'booking') {
    renderBookedTicketsList();
    autoFetchBookedTicketsStatus(false);
  }
});

window.addEventListener('storage', (e) => {
  if (e.key === BOOKED_TICKETS_KEY && typeof currentPage !== 'undefined' && currentPage === 'booking') {
    renderBookedTicketsList();
    autoFetchBookedTicketsStatus(false);
  }
});
