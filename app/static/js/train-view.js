/* train-view.js — Between-Stations Results List, Live Train Page & Vertical Route Timeline */

async function searchBetweenStationsDashboard() {
  const fromVal = acControllers.from.getQueryValue();
  const toVal = acControllers.to.getQueryValue();
  const selectedDate = document.getElementById('dash-between-date')?.value || '';
  if (!fromVal || !toVal) {
    alert('Please select or enter both From and To stations.');
    return;
  }

  const btn = document.getElementById('dash-between-btn');
  const spinner = document.getElementById('dash-between-spinner');
  const label = document.getElementById('dash-between-label');
  btn.disabled = true;
  spinner.classList.remove('hidden');
  label.textContent = 'Finding Complete Train List...';

  try {
    const res = await fetch(`/api/trains/between/${encodeURIComponent(fromVal)}/${encodeURIComponent(toVal)}?live=true`);
    const data = await res.json();
    if (!res.ok) {
      alert(`Search Error (${data.code || res.status}): ${data.error || 'Could not find trains'}`);
      return;
    }

    acControllers.from.setStationValue(data.from_station_code, data.from_station_name);
    acControllers.to.setStationValue(data.to_station_code, data.to_station_name);

    currentBetweenResponse = data;
    document.getElementById('results-title').textContent = `${data.from_station_name} (${data.from_station_code}) → ${data.to_station_name} (${data.to_station_code})`;
    document.getElementById('results-summary-text').textContent = data.voice_summary;
    document.getElementById('between-filter-input').value = '';
    document.getElementById('results-date-input').value = selectedDate;
    document.getElementById('between-sort-select').value = 'default';
    renderFilteredBetweenTrains();

    showPage('results');
  } catch (err) {
    alert(`Network error: ${err.message}`);
  } finally {
    btn.disabled = false;
    spinner.classList.add('hidden');
    label.textContent = 'Find Complete Train List →';
  }
}

function renderFilteredBetweenTrains() {
  const container = document.getElementById('between-list');
  container.innerHTML = '';
  if (!currentBetweenResponse) return;

  const filter = (document.getElementById('between-filter-input').value || '').trim().toLowerCase();
  const selectedDate = document.getElementById('results-date-input')?.value || '';
  const selectedDayAbbr = getWeekdayAbbrFromIso(selectedDate);
  const sortBy = document.getElementById('between-sort-select').value || 'default';

  const allTrains = currentBetweenResponse.trains || [];
  let trains = allTrains.filter((t) => {
    if (selectedDate && !trainRunsOnIsoDate(t.run_days, selectedDate)) {
      return false;
    }
    if (!filter) return true;
    return (
      String(t.train_number).toLowerCase().includes(filter) ||
      String(t.train_name).toLowerCase().includes(filter) ||
      String(t.train_type || '').toLowerCase().includes(filter)
    );
  });

  const countBadge = document.getElementById('results-count-badge');
  if (selectedDate && selectedDayAbbr) {
    countBadge.textContent = `${trains.length} of ${allTrains.length} Trains (${selectedDayAbbr.toUpperCase()} ${selectedDate})`;
  } else {
    countBadge.textContent = `${trains.length} Train${trains.length === 1 ? '' : 's'}`;
  }

  if (sortBy === 'departure') {
    trains = [...trains].sort((a, b) => String(a.departure_time || '99:99').localeCompare(String(b.departure_time || '99:99')));
  } else if (sortBy === 'duration') {
    trains = [...trains].sort((a, b) => (a.duration_minutes ?? 99999) - (b.duration_minutes ?? 99999));
  } else if (sortBy === 'number') {
    trains = [...trains].sort((a, b) => String(a.train_number).localeCompare(String(b.train_number)));
  }

  if (!trains.length) {
    container.innerHTML = `<div class="col-span-full text-sm text-slate-500 py-8 text-center">No matching trains found${selectedDate ? ` for ${escapeHtml(selectedDate)} (${escapeHtml((selectedDayAbbr || '').toUpperCase())})` : ''}.</div>`;
    return;
  }

  const toCode = currentBetweenResponse.to_station_code;
  const toName = currentBetweenResponse.to_station_name;

  trains.forEach((t) => {
    const dur = t.duration_minutes ? `${Math.floor(t.duration_minutes / 60)}h ${t.duration_minutes % 60}m` : '-';
    const card = document.createElement('div');
    card.className = 'p-4 rounded-xl bg-slate-50 dark:bg-slate-950/85 hover:bg-slate-100 dark:hover:bg-slate-800/70 border border-slate-200 dark:border-slate-800 hover:border-sky-500/50 transition cursor-pointer space-y-2.5 shadow-sm';
    card.onclick = () => selectTrainFromResults(t.train_number, t.train_name, toCode, toName, true);

    const runDaysHtml = (t.run_days || []).slice(0, 7).map((d) => {
      const isMatch = selectedDayAbbr && String(d).trim().toLowerCase().startsWith(selectedDayAbbr);
      const cls = isMatch
        ? 'px-1.5 py-0.5 rounded bg-emerald-500/20 border border-emerald-500/50 text-[10px] text-emerald-700 dark:text-emerald-300 font-bold'
        : 'px-1.5 py-0.5 rounded bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-[10px] text-slate-600 dark:text-slate-300';
      return `<span class="${cls}">${escapeHtml(d)}</span>`;
    }).join('');

    card.innerHTML = `
      <div class="flex items-start justify-between gap-2">
        <div class="flex items-center gap-2 min-w-0">
          <span class="px-2 py-0.5 rounded-lg bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/30 font-mono text-xs font-bold">${escapeHtml(t.train_number)}</span>
          <span class="font-bold text-sm text-slate-900 dark:text-white truncate">${escapeHtml(t.train_name)}</span>
          ${t.train_type ? `<span class="px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800 text-[10px] text-slate-600 dark:text-slate-400">${escapeHtml(t.train_type)}</span>` : ''}
        </div>
        <div class="flex items-center gap-1.5 shrink-0">
          <button type="button" class="results-book-btn px-2.5 py-1 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30 text-xs font-semibold">🎫 Book</button>
          <span class="px-2.5 py-1 rounded-lg bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/30 text-xs font-semibold">Live Map →</span>
        </div>
      </div>
      <div class="flex flex-wrap items-center justify-between gap-2 text-xs font-mono">
        <div class="flex items-center gap-2">
          <span class="text-emerald-600 dark:text-emerald-400 font-bold text-sm">${escapeHtml(t.departure_time || '--:--')}</span>
          <span class="text-slate-400">━━</span>
          <span class="text-slate-500 dark:text-slate-400 text-[11px]">${escapeHtml(dur)}${t.halts_between != null ? ` • ${t.halts_between} halts` : ''}</span>
          <span class="text-slate-400">━━</span>
          <span class="text-amber-600 dark:text-amber-400 font-bold text-sm">${escapeHtml(t.arrival_time || '--:--')}</span>
        </div>
        ${t.live_status_type ? `<span class="text-[11px] text-indigo-600 dark:text-indigo-300">${escapeHtml(t.live_status_type)}</span>` : ''}
      </div>
      ${runDaysHtml ? `<div class="flex flex-wrap gap-1">${runDaysHtml}</div>` : ''}
    `;
    const bookBtn = card.querySelector('.results-book-btn');
    if (bookBtn) {
      bookBtn.onclick = (e) => {
        e.stopPropagation();
        openTicketBookingModal({
          train_number: t.train_number,
          train_name: t.train_name,
          from_station: `${currentBetweenResponse.from_station_name} (${currentBetweenResponse.from_station_code})`,
          to_station: `${toName} (${toCode})`,
          travel_date: selectedDate || resolvePresetDate('today'),
        });
      };
    }
    container.appendChild(card);
  });
}

async function selectTrainFromResults(trainNumber, trainName, targetCode, targetName, fromResultsPage = false) {
  acControllers.train.selectedItem = { train_number: trainNumber, train_name: trainName };
  acControllers.train.input.value = `${trainNumber} - ${trainName}`;
  acControllers.train._syncClearBtn();
  saveRecentTrain({ train_number: trainNumber, train_name: trainName });

  if (targetCode) acControllers.targetStation.setStationValue(targetCode, targetName || targetCode);
  await openTrainDetailPage(trainNumber, targetCode, { fromResults: fromResultsPage });
}

async function spotTrainDashboard() {
  const rawTrain = acControllers.train.getQueryValue();
  const stationVal = acControllers.targetStation.getQueryValue();
  if (!rawTrain) {
    alert('Please enter or select a train name or number.');
    return;
  }

  const btn = document.getElementById('dash-spot-btn');
  const spinner = document.getElementById('dash-spot-spinner');
  const label = document.getElementById('dash-spot-label');
  btn.disabled = true;
  spinner.classList.remove('hidden');
  label.textContent = 'Loading Live Map & Route...';

  try {
    let trainNumber = rawTrain;
    if (!/^\d{4,5}$/.test(rawTrain)) {
      const spotDate = document.getElementById('dash-spot-date')?.value || '';
      const dateParam = spotDate ? `&date=${encodeURIComponent(spotDate)}` : '';
      const searchRes = await fetch(`/api/trains/search?q=${encodeURIComponent(rawTrain)}&limit=5${dateParam}`);
      const matches = await searchRes.json();
      if (!searchRes.ok || !Array.isArray(matches) || matches.length === 0) {
        alert(`No train found matching "${rawTrain}". Try selecting a train from the dropdown.`);
        return;
      }
      acControllers.train.selectItem(matches[0]);
      trainNumber = matches[0].train_number;
    }
    await openTrainDetailPage(trainNumber, stationVal, { fromResults: false });
  } catch (err) {
    alert(`Network error: ${err.message}`);
  } finally {
    btn.disabled = false;
    spinner.classList.add('hidden');
    label.textContent = 'View Live Map & Route →';
  }
}

async function fetchTrainData() {
  const trainNumber = (document.getElementById('train-input')?.value || '').trim();
  const station = acControllers.directStation?.getQueryValue?.() || '';
  await openTrainDetailPage(trainNumber, station, { fromResults: false });
}

async function openTrainDetailPage(trainNumber, stationCode, { fromResults = false } = {}) {
  const query = stationCode ? `?station=${encodeURIComponent(stationCode)}` : '';
  let data = null;
  let usedOffline = false;
  try {
    const res = await fetch(`/api/trains/${encodeURIComponent(trainNumber)}/live${query}`);
    const body = await res.json();
    if (!res.ok) {
      alert(`Error (${body.code || res.status}): ${body.error || 'Failed to fetch train'}`);
      return;
    }
    data = body;
    if (typeof cacheTrainForOffline === 'function') cacheTrainForOffline(data);
  } catch (err) {
    const cached = typeof getOfflineCachedTrain === 'function' ? getOfflineCachedTrain(trainNumber) : null;
    if (cached && typeof computeOfflineDeadReckoning === 'function') {
      data = computeOfflineDeadReckoning(cached);
      usedOffline = true;
    } else {
      alert(`Network error: ${err.message}`);
      return;
    }
  }

  const offlineBanner = document.getElementById('td-offline-banner');
  if (offlineBanner) {
    if (usedOffline && data) {
      offlineBanner.textContent = `📶 Offline Mode — Estimated schedule position (${data._offlineMinutesAgo || 0}m since last signal).`;
      offlineBanner.classList.remove('hidden');
    } else {
      offlineBanner.classList.add('hidden');
    }
  }

  currentTrackContext = {
    mode: 'live',
    trainNumber: data.train_number,
    scenario: null,
    stationCode: stationCode || (data.target_station ? data.target_station.station_code : null),
    fromResults,
  };

  document.getElementById('train-back-results-btn').classList.toggle('hidden', !(fromResults && currentBetweenResponse));
  renderTrainDetailFor('td', data);
  showPage('train');
  renderGpsMap('td', data);
}

async function loadScenario(name, stationOverride = null) {
  const station = stationOverride !== null ? stationOverride : (acControllers.directStation?.getQueryValue?.() || '');
  const query = station ? `?station=${encodeURIComponent(station)}` : '';
  const res = await fetch(`/api/trains/simulate/${name}${query}`);
  const data = await res.json();
  if (!res.ok) {
    alert(`Simulation Error: ${data.error || res.status}`);
    return;
  }

  currentTrackContext = {
    mode: 'simulate',
    trainNumber: data.train_number,
    scenario: name,
    stationCode: station || (data.target_station ? data.target_station.station_code : null),
    fromResults: false,
  };

  document.getElementById('train-back-results-btn').classList.add('hidden');
  renderTrainDetailFor('td', data);
  showPage('train');
  renderGpsMap('td', data);
}

async function refreshCurrentTrain() {
  if (!currentTrackContext) return;
  const btn = document.getElementById('train-refresh-btn');
  btn.textContent = '↻ ...';
  try {
    if (currentTrackContext.mode === 'simulate' && currentTrackContext.scenario) {
      await loadScenario(currentTrackContext.scenario, currentTrackContext.stationCode || '');
    } else if (currentTrackContext.trainNumber) {
      await openTrainDetailPage(
        currentTrackContext.trainNumber,
        currentTrackContext.stationCode,
        { fromResults: currentTrackContext.fromResults }
      );
    }
  } finally {
    btn.textContent = '↻ Refresh Live';
  }
}

function toggleAutoRefresh() {
  if (autoRefreshTimer) {
    clearInterval(autoRefreshTimer);
    autoRefreshTimer = null;
  }
  const enabled = document.getElementById('auto-refresh-toggle')?.checked;
  if (enabled && currentTrackContext && currentPage === 'train') {
    autoRefreshTimer = setInterval(() => refreshCurrentTrain(), 30000);
  }
}

async function selectStationOnRoute(prefix, stationCode, stationName) {
  if (prefix === 'vc') {
    const trainNo = currentVoiceTrainData ? currentVoiceTrainData.train_number : '';
    const prompt = trainNo ? `${trainNo} ${stationName} (${stationCode}) kab pahunchegi?` : `${stationName} (${stationCode}) kab pahunchegi?`;
    setAiPrompt(prompt);
    await askAiAssistant();
    return;
  }
  if (!currentTrackContext) return;
  acControllers.targetStation.setStationValue(stationCode, stationName);
  if (currentTrackContext.mode === 'simulate' && currentTrackContext.scenario) {
    await loadScenario(currentTrackContext.scenario, stationCode);
  } else if (currentTrackContext.trainNumber) {
    await openTrainDetailPage(currentTrackContext.trainNumber, stationCode, { fromResults: currentTrackContext.fromResults });
  }
}

function setRouteViewMode(prefix, mode) {
  const tlWrap = document.getElementById(`${prefix}-timeline-wrapper`);
  const tbWrap = document.getElementById(`${prefix}-table-wrapper`);
  const tlBtn = document.getElementById(`${prefix}-view-timeline-btn`);
  const tbBtn = document.getElementById(`${prefix}-view-table-btn`);

  if (mode === 'timeline') {
    tlWrap.classList.remove('hidden');
    tbWrap.classList.add('hidden');
    tlBtn.className = 'px-3 py-1 rounded-lg font-semibold bg-sky-600 text-white';
    tbBtn.className = 'px-3 py-1 rounded-lg font-medium text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white';
  } else {
    tlWrap.classList.add('hidden');
    tbWrap.classList.remove('hidden');
    tlBtn.className = 'px-3 py-1 rounded-lg font-medium text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white';
    tbBtn.className = 'px-3 py-1 rounded-lg font-semibold bg-sky-600 text-white';
  }
}

function renderTrainDetailFor(prefix, data) {
  if (data?.train_number) {
    saveRecentTrain({
      train_number: data.train_number,
      train_name: data.train_name,
      source_code: data.journey_overview?.origin_station_code || null,
      destination_code: data.journey_overview?.destination_station_code || null,
      target_station: data.target_station?.station_code || null,
    });
  }
  if (prefix === 'td') {
    currentTrainPageData = data;
    currentSpokenText = data.voice_summary;
    if (typeof syncTrainWakeAlarmButton === 'function') syncTrainWakeAlarmButton();
    if (typeof loadCoachPulse === 'function') loadCoachPulse(data.train_number);
    document.getElementById('td-voice-summary').textContent = data.voice_summary;
    document.getElementById('td-source-tag').textContent = data.data_source;
    document.getElementById('td-json-viewer').textContent = JSON.stringify(data, null, 2);

    const freshBadge = document.getElementById('td-freshness-badge');
    freshBadge.textContent = `${data.data_freshness} DATA`;
    freshBadge.className = data.data_freshness === 'LIVE'
      ? 'px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/30'
      : data.data_freshness === 'ESTIMATED'
        ? 'px-3 py-1 rounded-full text-xs font-semibold bg-sky-500/10 text-sky-700 dark:text-sky-400 border border-sky-500/30'
        : 'px-3 py-1 rounded-full text-xs font-semibold bg-rose-500/10 text-rose-700 dark:text-rose-400 border border-rose-500/30';

    const updatedEl = document.getElementById('td-updated-desc');
    if (data.last_updated_timestamp) {
      updatedEl.textContent = `Updated: ${data.last_updated_timestamp}`;
      updatedEl.classList.remove('hidden');
    } else {
      updatedEl.classList.add('hidden');
    }
  } else {
    currentVoiceTrainData = data;
    document.getElementById('vc-telemetry-card').classList.remove('hidden');
  }

  const targetCard = document.getElementById(`${prefix}-target-card`);
  if (data.target_station) {
    targetCard.classList.remove('hidden');
    document.getElementById(`${prefix}-target-title`).textContent = `${data.target_station.station_name} (${data.target_station.station_code})`;
    document.getElementById(`${prefix}-target-badge`).textContent = data.target_station.status;
    document.getElementById(`${prefix}-target-eta`).textContent = data.target_station.expected_arrival || 'N/A';
    document.getElementById(`${prefix}-target-sched`).textContent = data.target_station.scheduled_arrival || 'N/A';
    document.getElementById(`${prefix}-target-platform`).textContent = data.target_station.platform ? `PF ${data.target_station.platform}` : 'TBA';
    document.getElementById(`${prefix}-target-stops`).textContent = `${data.target_station.stations_remaining_count}`;
  } else {
    targetCard.classList.add('hidden');
  }

  document.getElementById(`${prefix}-train-number`).textContent = data.train_number;
  document.getElementById(`${prefix}-train-name`).textContent = data.train_name;
  const pill = document.getElementById(`${prefix}-status-pill`);
  pill.textContent = data.running_status;
  pill.className = data.is_delayed
    ? 'px-3.5 py-1.5 rounded-xl text-xs font-bold bg-amber-500/10 text-amber-700 dark:text-amber-300 border border-amber-500/30'
    : 'px-3.5 py-1.5 rounded-xl text-xs font-bold bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/30';

  document.getElementById(`${prefix}-location-desc`).textContent = data.current_location?.readable_location
    ? `📍 ${data.current_location.readable_location}`
    : `📍 ${data.running_status}`;

  const jpBox = document.getElementById(`${prefix}-jp-box`);
  const jo = data.journey_overview;
  if (jo && jo.origin_station_name && jo.destination_station_name) {
    jpBox.classList.remove('hidden');
    document.getElementById(`${prefix}-jp-origin`).textContent = `${jo.origin_station_name} (${jo.origin_station_code || ''})`;
    document.getElementById(`${prefix}-jp-dest`).textContent = `${jo.destination_station_name} (${jo.destination_station_code || ''})`;
    const pct = Math.min(100, Math.max(0, Number(jo.journey_progress_percent || 0)));
    document.getElementById(`${prefix}-jp-bar`).style.width = `${pct}%`;
    const parts = [`${Math.round(pct)}%`];
    if (jo.completed_stations_count != null && jo.total_stations_count != null) {
      parts.push(`${jo.completed_stations_count}/${jo.total_stations_count} stops`);
    }
    if (jo.total_distance_km != null) parts.push(`${Math.round(jo.total_distance_km)} km`);
    document.getElementById(`${prefix}-jp-stats`).textContent = parts.join(' • ');
  } else {
    jpBox.classList.add('hidden');
  }

  document.getElementById(`${prefix}-last-station`).textContent = data.last_reported_station
    ? `${data.last_reported_station.station_name} (${data.last_reported_station.station_code})`
    : 'N/A';
  document.getElementById(`${prefix}-next-station`).textContent = data.next_station
    ? `${data.next_station.station_name} (${data.next_station.station_code})`
    : 'Destination';

  document.getElementById(`${prefix}-route-filter`).value = '';
  renderRouteStationsFor(prefix);
}

function renderRouteStationsFor(prefix) {
  const data = prefix === 'td' ? currentTrainPageData : currentVoiceTrainData;
  if (!data) return;

  const filterText = (document.getElementById(`${prefix}-route-filter`).value || '').trim().toLowerCase();
  const allStations = data.all_stations || [];
  const targetCode = data.target_station ? data.target_station.station_code : null;
  const lastCode = data.last_reported_station ? data.last_reported_station.station_code : null;
  const nextCode = data.next_station ? data.next_station.station_code : null;

  let trainAfterIndex = -1;
  if (lastCode) trainAfterIndex = allStations.findIndex((s) => s.station_code === lastCode);
  if (trainAfterIndex === -1 && nextCode) {
    const nextIdx = allStations.findIndex((s) => s.station_code === nextCode);
    if (nextIdx > 0) trainAfterIndex = nextIdx - 1;
  }
  if (trainAfterIndex === -1) {
    for (let i = 0; i < allStations.length; i++) {
      if (allStations[i].has_departed) trainAfterIndex = i;
    }
  }

  const timeline = document.getElementById(`${prefix}-timeline`);
  timeline.innerHTML = '';

  if (!allStations.length) {
    timeline.innerHTML = '<div class="text-xs text-slate-500 py-4">No route station schedule available for this train.</div>';
  } else {
    const line = document.createElement('div');
    line.className = 'absolute left-[11px] top-3 bottom-3 w-0.5 bg-slate-200 dark:bg-slate-800';
    timeline.appendChild(line);

    let renderedCount = 0;

    allStations.forEach((st, idx) => {
      const matchesFilter = !filterText ||
        String(st.station_name).toLowerCase().includes(filterText) ||
        String(st.station_code).toLowerCase().includes(filterText);

      if (matchesFilter) {
        renderedCount++;
        const isTarget = targetCode && st.station_code === targetCode;
        const isNext = nextCode && st.station_code === nextCode;
        const departed = Boolean(st.has_departed);

        const row = document.createElement('div');
        row.className = `relative flex items-start justify-between gap-3 p-3 rounded-xl border transition cursor-pointer ${
          isTarget
            ? 'bg-indigo-500/15 border-indigo-500/50 shadow-sm'
            : isNext
              ? 'bg-sky-500/10 border-sky-500/30 hover:border-sky-400/60'
              : departed
                ? 'bg-slate-50/70 dark:bg-slate-950/40 border-slate-200 dark:border-slate-800/50 opacity-65 hover:opacity-100'
                : 'bg-white dark:bg-slate-950/70 border-slate-200 dark:border-slate-800 hover:border-slate-400 dark:hover:border-slate-600'
        }`;
        row.onclick = () => selectStationOnRoute(prefix, st.station_code, st.station_name);

        const dotClass = isTarget
          ? 'bg-indigo-500 ring-4 ring-indigo-500/25'
          : isNext
            ? 'bg-sky-500 ring-4 ring-sky-500/25'
            : departed
              ? 'bg-emerald-500/80'
              : 'bg-slate-400 dark:bg-slate-600 border border-slate-300 dark:border-slate-400';

        const schedTime = st.scheduled_arrival || st.scheduled_departure || '--:--';
        const expTime = st.actual_or_estimated_arrival || st.actual_or_estimated_departure || schedTime;
        const delayBadge = (st.delay_minutes && st.delay_minutes > 0)
          ? `<span class="text-[10px] text-amber-600 dark:text-amber-400 font-mono">+${st.delay_minutes}m</span>`
          : '';
        const metaParts = [];
        if (st.distance_from_origin_km != null) metaParts.push(`${Math.round(st.distance_from_origin_km)} km`);
        if (st.day_count) metaParts.push(`Day ${st.day_count}`);
        if (st.halt_duration_minutes) metaParts.push(`${st.halt_duration_minutes}m halt`);

        row.innerHTML = `
          <span class="absolute -left-[21px] top-4 w-3 h-3 rounded-full ${dotClass}"></span>
          <div class="min-w-0 space-y-0.5">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="text-xs sm:text-sm font-bold text-slate-900 dark:text-white">${escapeHtml(st.station_name)}</span>
              <span class="text-[11px] font-mono text-slate-500 dark:text-slate-400">(${escapeHtml(st.station_code)})</span>
              ${isTarget ? '<span class="px-1.5 py-0.5 rounded bg-indigo-500/25 text-indigo-800 dark:text-indigo-200 text-[10px] font-bold">YOUR STOP</span>' : ''}
              ${isNext && !isTarget ? '<span class="px-1.5 py-0.5 rounded bg-sky-500/20 text-sky-700 dark:text-sky-300 text-[10px] font-bold">NEXT</span>' : ''}
            </div>
            <div class="text-[11px] text-slate-500 dark:text-slate-400 font-mono">
              ${escapeHtml(metaParts.join(' • ') || 'Scheduled Halt')}
            </div>
          </div>
          <div class="shrink-0 text-right space-y-0.5 font-mono">
            <div class="flex items-center justify-end gap-1.5 text-xs">
              <span class="text-slate-400">${escapeHtml(schedTime)}</span>
              <span class="text-slate-400">→</span>
              <span class="${departed ? 'text-slate-600 dark:text-slate-300' : 'text-emerald-600 dark:text-emerald-400 font-bold'}">${escapeHtml(expTime)}</span>
            </div>
            <div class="flex items-center justify-end gap-1.5">
              ${delayBadge}
              <span class="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-[10px] text-sky-700 dark:text-sky-300">${st.platform ? `PF ${escapeHtml(st.platform)}` : 'PF -'}</span>
            </div>
          </div>
        `;
        timeline.appendChild(row);
      }

      if (!filterText && idx === trainAfterIndex && idx < allStations.length - 1) {
        const speedText = data.current_location?.speed_kmh != null
          ? ` • ${Math.round(data.current_location.speed_kmh)} km/h`
          : '';
        const marker = document.createElement('div');
        marker.className = 'relative my-1.5 px-3 py-2 rounded-xl bg-gradient-to-r from-sky-500/15 to-emerald-500/15 border border-sky-400/50 flex items-center justify-between gap-2 text-xs shadow-sm';
        marker.innerHTML = `
          <span class="absolute -left-[23px] top-1/2 -translate-y-1/2 w-4 h-4 rounded-full bg-sky-500 ring-4 ring-sky-400/30 animate-pulse flex items-center justify-center text-[9px] text-white font-black">▶</span>
          <div class="flex items-center gap-2 min-w-0">
            <span class="text-sm">🚆</span>
            <span class="font-semibold text-sky-800 dark:text-sky-200 truncate">${escapeHtml(data.current_location?.readable_location || data.running_status)}</span>
          </div>
          <span class="shrink-0 font-mono text-[11px] font-bold text-emerald-700 dark:text-emerald-300">${escapeHtml(data.delay_minutes > 0 ? `${data.delay_minutes}m late` : 'On Time')}${escapeHtml(speedText)}</span>
        `;
        timeline.appendChild(marker);
      }
    });

    if (renderedCount === 0) {
      timeline.innerHTML = '<div class="text-xs text-slate-500 py-4">No stations match your search filter.</div>';
    }
  }

  const tbody = document.getElementById(`${prefix}-table-body`);
  tbody.innerHTML = '';
  allStations.forEach((st) => {
    const matchesFilter = !filterText ||
      String(st.station_name).toLowerCase().includes(filterText) ||
      String(st.station_code).toLowerCase().includes(filterText);
    if (!matchesFilter) return;

    const isTarget = targetCode && st.station_code === targetCode;
    const tr = document.createElement('tr');
    tr.className = `cursor-pointer hover:bg-slate-100 dark:hover:bg-slate-800/60 transition ${isTarget ? 'bg-sky-500/15 font-semibold' : (st.has_departed ? 'opacity-55' : '')}`;
    tr.onclick = () => selectStationOnRoute(prefix, st.station_code, st.station_name);
    tr.innerHTML = `
      <td class="py-2 px-3 text-slate-900 dark:text-white">${escapeHtml(st.station_name)} <span class="text-slate-500">(${escapeHtml(st.station_code)})</span></td>
      <td class="py-2 px-3 text-slate-500 dark:text-slate-400">${escapeHtml(st.scheduled_arrival || st.scheduled_departure || '--:--')}</td>
      <td class="py-2 px-3 text-emerald-600 dark:text-emerald-400">${escapeHtml(st.actual_or_estimated_arrival || st.scheduled_arrival || '--:--')}</td>
      <td class="py-2 px-3 text-sky-700 dark:text-sky-400">${escapeHtml(st.platform || '-')}</td>
      <td class="py-2 px-3">${st.has_departed ? 'Departed' : (isTarget ? 'YOUR STOP' : 'Upcoming')}</td>
    `;
    tbody.appendChild(tr);
  });
}

let activeCallPollTimer = null;

function toggleCallMeCard(forceState) {
  const card = document.getElementById('td-call-me-card');
  if (!card) return;
  const shouldShow = typeof forceState === 'boolean' ? forceState : card.classList.contains('hidden');
  card.classList.toggle('hidden', !shouldShow);
  if (shouldShow) {
    showCallStatusError('', 'td-call-error-banner');
    const inp = document.getElementById('td-call-phone-input');
    if (inp) {
      if (!inp.value.trim()) {
        try {
          const savedPhone = localStorage.getItem(LAST_CALL_PHONE_KEY);
          if (savedPhone) inp.value = savedPhone;
        } catch (e) {}
      }
      inp.focus();
    }
  }
}

function renderCallStatusBox(data, boxId = 'td-call-status-box') {
  const box = document.getElementById(boxId);
  if (!box) return;
  box.classList.remove('hidden');

  const statusColors = {
    initiated: 'bg-sky-500/15 text-sky-700 dark:text-sky-300',
    queued: 'bg-sky-500/15 text-sky-700 dark:text-sky-300',
    ringing: 'bg-amber-500/15 text-amber-700 dark:text-amber-300',
    'in-progress': 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300',
    completed: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300',
    simulated: 'bg-amber-500/15 text-amber-800 dark:text-amber-200',
    failed: 'bg-rose-500/15 text-rose-700 dark:text-rose-300',
  };
  const badgeCls = statusColors[data.status] || 'bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300';

  const audioHtml = data.audio_base64
    ? `<div class="pt-1"><audio controls autoplay class="w-full h-9" src="data:audio/wav;base64,${data.audio_base64}"></audio></div>`
    : '';

  box.innerHTML = `
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex items-center gap-2">
        <span class="px-2.5 py-0.5 rounded-full font-bold uppercase text-[11px] ${badgeCls}">${escapeHtml(data.status)}</span>
        <span class="font-mono text-slate-600 dark:text-slate-400">${escapeHtml(data.call_id)} • ${escapeHtml(data.provider.toUpperCase())}</span>
      </div>
      <span class="text-slate-500">${escapeHtml(data.phone_number)}</span>
    </div>
    <p class="text-slate-800 dark:text-slate-200 leading-relaxed"><strong>Call Script:</strong> ${escapeHtml(data.spoken_message)}</p>
    ${data.detail ? `<p class="text-[11px] text-slate-500 dark:text-slate-400">${escapeHtml(data.detail)}</p>` : ''}
    ${audioHtml}
  `;
}

const LAST_CALL_PHONE_KEY = 'railsaathi_last_call_phone';

function showCallStatusError(msg, bannerId = 'cs-error-banner') {
  const banner = document.getElementById(bannerId);
  if (!banner) {
    if (msg) alert(msg);
    return;
  }
  if (!msg) {
    banner.classList.add('hidden');
    banner.textContent = '';
    return;
  }
  banner.textContent = msg;
  banner.classList.remove('hidden');
}

function switchCallStatusTab(tab) {
  const isCallback = tab !== 'helpline';
  document.getElementById('cs-panel-callback')?.classList.toggle('hidden', !isCallback);
  document.getElementById('cs-panel-helpline')?.classList.toggle('hidden', isCallback);

  const cbBtn = document.getElementById('cs-tab-callback');
  const hlBtn = document.getElementById('cs-tab-helpline');
  const activeCls = 'py-2.5 px-3 rounded-xl bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm transition flex items-center justify-center gap-1.5';
  const idleCls = 'py-2.5 px-3 rounded-xl text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white transition flex items-center justify-center gap-1.5';
  if (cbBtn) cbBtn.className = isCallback ? activeCls : idleCls;
  if (hlBtn) hlBtn.className = !isCallback ? activeCls : idleCls;
}

function setCallStatusLang(lang) {
  const hidden = document.getElementById('cs-lang-select');
  if (hidden) hidden.value = lang;
  const hiBtn = document.getElementById('cs-lang-hi');
  const enBtn = document.getElementById('cs-lang-en');
  const activeCls = 'py-2.5 px-3 rounded-xl border-2 border-sky-500 bg-sky-500/10 text-sky-700 dark:text-sky-300 text-xs font-bold transition';
  const idleCls = 'py-2.5 px-3 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-slate-600 dark:text-slate-300 text-xs font-semibold hover:border-slate-300 transition';
  if (hiBtn) hiBtn.className = lang === 'hi-IN' ? activeCls : idleCls;
  if (enBtn) enBtn.className = lang === 'en-IN' ? activeCls : idleCls;
}

function prefillCallStation(code) {
  const el = document.getElementById('cs-station-input');
  if (el) {
    el.value = code;
    el.focus();
  }
}

async function initiateOutboundStatusCall({ phoneVal, trainNumber, stationCode, langVal, btn, boxId }) {
  const isDock = boxId === 'cs-status-box';
  const bannerId = isDock ? 'cs-error-banner' : 'td-call-error-banner';
  const notifyErr = (m) => showCallStatusError(m, bannerId);
  showCallStatusError('', bannerId);

  if (!trainNumber || !/^\d{4,5}$/.test(trainNumber.trim())) {
    notifyErr('Please enter a valid 4 or 5-digit train number (e.g. 12919).');
    return;
  }
  if (!phoneVal) {
    notifyErr('Please enter your 10-digit mobile number.');
    return;
  }

  try {
    localStorage.setItem(LAST_CALL_PHONE_KEY, phoneVal);
  } catch (e) {}

  if (activeCallPollTimer) {
    clearInterval(activeCallPollTimer);
    activeCallPollTimer = null;
  }

  btn.disabled = true;
  btn.textContent = 'Calling...';

  try {
    const res = await fetch('/api/telephony/call-status', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        phone_number: phoneVal,
        train_number: trainNumber.trim(),
        station: stationCode ? stationCode.trim() : null,
        language: langVal,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      const msg = data.detail?.[0]?.msg || data.error || data.detail || 'Could not initiate phone call.';
      notifyErr(msg);
      return;
    }

    renderCallStatusBox(data, boxId);
    if (isDock) loadRecentCallStatuses();

    if (['initiated', 'queued', 'ringing', 'in-progress'].includes(data.status)) {
      activeCallPollTimer = setInterval(async () => {
        try {
          const pollRes = await fetch(`/api/telephony/calls/${encodeURIComponent(data.call_id)}`);
          if (!pollRes.ok) return;
          const pollData = await pollRes.json();
          renderCallStatusBox(pollData, boxId);
          if (!['initiated', 'queued', 'ringing', 'in-progress'].includes(pollData.status)) {
            clearInterval(activeCallPollTimer);
            activeCallPollTimer = null;
            if (boxId === 'cs-status-box') loadRecentCallStatuses();
          }
        } catch (e) {}
      }, 3000);
    }
  } catch (err) {
    alert(`Network error: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = '📞 Call Me Now';
  }
}

async function requestTrainStatusPhoneCall() {
  if (!currentTrainPageData) {
    alert('Please open a live train first.');
    return;
  }
  await initiateOutboundStatusCall({
    phoneVal: (document.getElementById('td-call-phone-input')?.value || '').trim(),
    trainNumber: currentTrainPageData.train_number,
    stationCode: currentTrainPageData.target_station?.station_code || null,
    langVal: document.getElementById('td-call-lang-select')?.value || 'hi-IN',
    btn: document.getElementById('td-call-submit-btn'),
    boxId: 'td-call-status-box',
  });
}

function openCallStatusPage() {
  showPage('call-status', { pushHash: false });
  showCallStatusError('');
  const td = currentTrainPageData || currentVoiceTrainData;
  const trainEl = document.getElementById('cs-train-input');
  const stEl = document.getElementById('cs-station-input');
  const phoneEl = document.getElementById('cs-phone-input');
  if (td && trainEl && !trainEl.value.trim()) {
    trainEl.value = td.train_number || '';
  }
  if (td?.target_station?.station_code && stEl && !stEl.value.trim()) {
    stEl.value = td.target_station.station_code;
  }
  if (phoneEl && !phoneEl.value.trim()) {
    try {
      const savedPhone = localStorage.getItem(LAST_CALL_PHONE_KEY);
      if (savedPhone) phoneEl.value = savedPhone;
    } catch (e) {}
  }
  loadRecentCallStatuses();
}

function closeCallStatusPage() {
  if (typeof returnFromPanelPage === 'function') {
    returnFromPanelPage();
  } else {
    navigateTo('home');
  }
}

async function requestCallStatusFromDock() {
  await initiateOutboundStatusCall({
    phoneVal: (document.getElementById('cs-phone-input')?.value || '').trim(),
    trainNumber: (document.getElementById('cs-train-input')?.value || '').trim(),
    stationCode: (document.getElementById('cs-station-input')?.value || '').trim() || null,
    langVal: document.getElementById('cs-lang-select')?.value || 'hi-IN',
    btn: document.getElementById('cs-submit-btn'),
    boxId: 'cs-status-box',
  });
}

function prefillCallStatusTrain(trainNumber, stationCode) {
  switchCallStatusTab('callback');
  showCallStatusError('');
  const el = document.getElementById('cs-train-input');
  if (el) {
    el.value = trainNumber;
    el.focus();
  }
  if (stationCode) {
    const st = document.getElementById('cs-station-input');
    if (st) st.value = stationCode;
  }
}

async function copyHelplineNumber() {
  const num = '+17372508034';
  const btn = document.getElementById('cs-copy-num-btn');
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(num);
    }
    if (btn) {
      const orig = btn.textContent;
      btn.textContent = '✅ Copied!';
      setTimeout(() => { btn.textContent = orig; }, 1800);
    }
  } catch (e) {}
}

async function loadRecentCallStatuses() {
  const listEl = document.getElementById('cs-recent-list');
  if (!listEl) return;
  try {
    const res = await fetch('/api/telephony/calls?limit=5');
    if (!res.ok) {
      listEl.textContent = 'Could not load recent calls.';
      return;
    }
    const data = await res.json();
    const calls = data.calls || [];
    if (!calls.length) {
      listEl.innerHTML = '<div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-950 border border-dashed border-slate-200 dark:border-slate-800 text-center text-slate-400">No outbound status calls placed yet. Try requesting a callback above!</div>';
      return;
    }
    const badgeStyles = {
      completed: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300',
      initiated: 'bg-sky-500/15 text-sky-700 dark:text-sky-300',
      queued: 'bg-sky-500/15 text-sky-700 dark:text-sky-300',
      ringing: 'bg-amber-500/15 text-amber-700 dark:text-amber-300',
      'in-progress': 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300',
      simulated: 'bg-amber-500/15 text-amber-800 dark:text-amber-200',
      failed: 'bg-rose-500/15 text-rose-700 dark:text-rose-300',
    };
    listEl.innerHTML = calls.map((c) => {
      const cls = badgeStyles[c.status] || 'bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-200';
      const when = c.created_at ? new Date(c.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '';
      return `
        <div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3">
          <div class="min-w-0">
            <div class="font-bold text-slate-900 dark:text-white truncate">Train ${escapeHtml(c.train_number)}${c.train_name ? ` • ${escapeHtml(c.train_name)}` : ''}</div>
            <div class="text-[11px] text-slate-500 dark:text-slate-400">${escapeHtml(c.phone_number)} • ${escapeHtml(c.provider.toUpperCase())}${when ? ` • ${escapeHtml(when)}` : ''}</div>
          </div>
          <div class="shrink-0 flex items-center gap-2">
            <span class="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${cls}">${escapeHtml(c.status)}</span>
            <button type="button" onclick="prefillCallStatusTrain('${escapeHtml(c.train_number)}', '${escapeHtml(c.station || '')}')"
              class="px-2.5 py-1 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-[11px] font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition">
              Reuse
            </button>
          </div>
        </div>
      `;
    }).join('');
  } catch (e) {
    listEl.textContent = 'Could not load recent calls.';
  }
}
