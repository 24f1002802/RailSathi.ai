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

function openTicketBookingModal(prefill = {}) {
  const view = document.getElementById('booking-modal');
  if (!view) return;
  showPage('booking', { pushHash: false });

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

function confirmTicketBooking() {
  const fromSt = (document.getElementById('bk-from-input')?.value || '').trim();
  const toSt = (document.getElementById('bk-to-input')?.value || '').trim();
  const trainVal = (document.getElementById('bk-train-input')?.value || '').trim();
  const dateVal = (document.getElementById('bk-date-input')?.value || '').trim();
  const cls = document.getElementById('bk-class-select')?.value || '3A';
  const paxName = (document.getElementById('bk-pax-name')?.value || '').trim();
  const paxAge = (document.getElementById('bk-pax-age')?.value || '').trim();
  const phone = (document.getElementById('bk-pax-phone')?.value || '').trim();
  const berth = document.getElementById('bk-berth-select')?.value || 'Lower';
  const paxCount = Math.max(1, Math.min(6, parseInt(document.getElementById('bk-pax-count')?.value || '1', 10) || 1));

  const trainNumMatch = trainVal.match(/\b(\d{4,5})\b/);
  const trainNumber = trainNumMatch ? trainNumMatch[1] : trainVal;
  const coachPrefix = CLASS_COACH_PREFIX[cls] || 'B';
  const coach = `${coachPrefix}${Math.floor(1 + Math.random() * 5)}`;
  const seat = `${Math.floor(1 + Math.random() * 64)}`;
  const pnr = `241${Math.floor(1000000 + Math.random() * 8999999)}`;
  const fare = (CLASS_FARES_INR[cls] || 1150) * paxCount;

  const ticket = {
    pnr,
    trainNumber,
    trainDisplay: trainVal,
    fromStation: fromSt,
    toStation: toSt,
    travelDate: dateVal,
    travelClass: cls,
    berth,
    coach,
    seat,
    coachSeat: `${coach} / ${seat}`,
    passengerName: paxName,
    passengerAge: paxAge,
    passengerCount: paxCount,
    phone,
    fare,
    status: 'CNF',
    bookedAt: new Date().toISOString(),
  };

  saveBookedTicket(ticket);

  document.getElementById('bk-confirm-step').classList.add('hidden');
  const successBox = document.getElementById('bk-success-box');
  successBox.classList.remove('hidden');
  successBox.innerHTML = `
    <div class="space-y-2">
      <div class="font-bold text-emerald-700 dark:text-emerald-300">✅ Ticket Confirmed! PNR: <span class="font-mono">${escapeHtml(pnr)}</span></div>
      <div class="text-xs text-slate-700 dark:text-slate-200">
        ${escapeHtml(trainVal)} • ${escapeHtml(fromSt)} → ${escapeHtml(toSt)} (${escapeHtml(dateVal)})<br>
        Coach/Seat: <strong>${escapeHtml(ticket.coachSeat)}</strong> (${escapeHtml(cls)}) • Passenger: <strong>${escapeHtml(paxName)}</strong>
      </div>
      <div class="flex flex-wrap gap-2 pt-1">
        <button type="button" onclick="closeTicketBookingModal(); openUtilityModal('food');"
          class="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold">
          🍱 Order Food (Auto-fills from Ticket)
        </button>
        <button type="button" onclick="document.getElementById('bk-success-box').classList.add('hidden'); document.getElementById('bk-form-step').classList.remove('hidden');"
          class="px-3 py-1.5 rounded-lg bg-slate-200 dark:bg-slate-800 text-slate-800 dark:text-white text-xs font-semibold">
          Book Another
        </button>
      </div>
    </div>
  `;

  renderBookedTicketsList();
}

function renderBookedTicketsList() {
  const container = document.getElementById('bk-saved-tickets');
  if (!container) return;
  const tickets = getBookedTickets();
  if (!tickets.length) {
    container.innerHTML = '<div class="text-xs text-slate-500 py-2">No tickets booked yet on this device.</div>';
    return;
  }

  container.innerHTML = tickets.map((t) => `
    <div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs">
      <div class="min-w-0">
        <div class="font-bold text-slate-900 dark:text-white">
          <span class="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 font-mono text-[10px]">CNF</span>
          PNR ${escapeHtml(t.pnr)} • ${escapeHtml(t.trainDisplay || t.trainNumber)}
        </div>
        <div class="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
          ${escapeHtml(t.fromStation)} → ${escapeHtml(t.toStation)} (${escapeHtml(t.travelDate)}) • ${escapeHtml(t.coachSeat)} • ${escapeHtml(t.passengerName)}
        </div>
      </div>
      <div class="flex items-center gap-1.5">
        <button type="button" onclick="closeTicketBookingModal(); openUtilityModal('food');"
          class="px-2.5 py-1 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-[11px] font-semibold">
          🍱 Order Food
        </button>
        <button type="button" onclick="removeBookedTicket('${escapeHtml(t.pnr)}'); renderBookedTicketsList();"
          class="px-2 py-1 rounded-lg bg-rose-500/15 text-rose-700 dark:text-rose-300 text-[11px] font-semibold">
          Cancel
        </button>
      </div>
    </div>
  `).join('');
}
