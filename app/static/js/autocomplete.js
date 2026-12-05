/* autocomplete.js — Debounced Station/Train Autocomplete & Journey Date Filter Helpers */

const JS_WEEKDAYS = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'];

function resolvePresetDate(preset) {
  if (!preset) return '';
  if (preset !== 'today' && preset !== 'tomorrow') return preset;
  const d = new Date();
  if (preset === 'tomorrow') d.setDate(d.getDate() + 1);
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
}

function setHomeBetweenDate(preset) {
  const el = document.getElementById('dash-between-date');
  if (el) el.value = resolvePresetDate(preset);
}

function setSpotTrainDate(preset) {
  const el = document.getElementById('dash-spot-date');
  if (el) el.value = resolvePresetDate(preset);
}

function setResultsDate(preset) {
  const el = document.getElementById('results-date-input');
  if (el) el.value = resolvePresetDate(preset);
  if (typeof renderFilteredBetweenTrains === 'function') renderFilteredBetweenTrains();
}

function getWeekdayAbbrFromIso(isoDate) {
  if (!isoDate) return null;
  const d = new Date(`${isoDate}T00:00:00`);
  if (Number.isNaN(d.getTime())) return null;
  return JS_WEEKDAYS[d.getDay()];
}

function trainRunsOnIsoDate(runDays, isoDate) {
  if (!isoDate || !Array.isArray(runDays) || runDays.length === 0) return true;
  const abbr = getWeekdayAbbrFromIso(isoDate);
  if (!abbr) return true;
  const norm = runDays.map((x) => String(x || '').trim().toLowerCase());
  if (norm.some((d) => ['daily', 'all', 'all days', 'everyday', 'all_days'].includes(d))) return true;
  if (norm.some((d) => d === abbr || d.startsWith(abbr))) return true;
  if (runDays.length === 7 && runDays.every((x) => ['Y', 'N', '1', '0', 'TRUE', 'FALSE'].includes(String(x).trim().toUpperCase()))) {
    const jsDay = new Date(`${isoDate}T00:00:00`).getDay();
    const monIdx = (jsDay + 6) % 7;
    return ['Y', '1', 'TRUE'].includes(String(runDays[monIdx]).trim().toUpperCase());
  }
  return false;
}

const clientAutocompleteCache = new Map();
let autocompleteRateLimitUntil = 0;
let autocompleteRateLimitMsg = '';

class SearchAutocomplete {
  constructor({ inputId, dropdownId, clearBtnId, wrapperId, kind, onSelect, onSubmitRaw }) {
    this.input = document.getElementById(inputId);
    this.dropdown = document.getElementById(dropdownId);
    this.clearBtn = clearBtnId ? document.getElementById(clearBtnId) : null;
    this.wrapper = document.getElementById(wrapperId);
    this.kind = kind;
    this.onSelect = onSelect || (() => {});
    this.onSubmitRaw = onSubmitRaw || null;

    this.selectedItem = null;
    this.items = [];
    this.activeIndex = -1;
    this.debounceTimer = null;
    this.abortController = null;

    if (this.input && this.dropdown) {
      this._bindEvents();
      this._syncClearBtn();
    }
  }

  _bindEvents() {
    this.input.addEventListener('input', () => {
      this.selectedItem = null;
      this._syncClearBtn();
      const q = this.input.value.trim();
      clearTimeout(this.debounceTimer);
      const minLen = /^\d+$/.test(q) ? 4 : 3;
      if (q.length < minLen) {
        if (q.length === 0) this._showRecents();
        else this.hide();
        return;
      }
      this.debounceTimer = setTimeout(() => this.search(q), 500);
    });

    this.input.addEventListener('focus', () => {
      const q = this.input.value.trim();
      if (q.length === 0) this._showRecents();
    });

    this.input.addEventListener('keydown', (e) => {
      const isOpen = !this.dropdown.classList.contains('hidden');
      if (e.key === 'ArrowDown' && isOpen) {
        e.preventDefault();
        if (this.items.length > 0) {
          this.activeIndex = (this.activeIndex + 1) % this.items.length;
          this._highlightActive();
        }
      } else if (e.key === 'ArrowUp' && isOpen) {
        e.preventDefault();
        if (this.items.length > 0) {
          this.activeIndex = (this.activeIndex - 1 + this.items.length) % this.items.length;
          this._highlightActive();
        }
      } else if (e.key === 'Enter') {
        if (isOpen && this.activeIndex >= 0 && this.items[this.activeIndex]) {
          e.preventDefault();
          this.selectItem(this.items[this.activeIndex]);
        } else if (this.onSubmitRaw) {
          e.preventDefault();
          this.hide();
          this.onSubmitRaw();
        }
      } else if (e.key === 'Escape') {
        this.hide();
      }
    });

    document.addEventListener('click', (e) => {
      if (this.wrapper && !this.wrapper.contains(e.target)) this.hide();
    });
  }

  _syncClearBtn() {
    if (!this.clearBtn || !this.input) return;
    this.clearBtn.classList.toggle('hidden', this.input.value.trim().length === 0);
  }

  _showRecents() {
    const recents = getRecent(this.kind === 'station' ? RECENT_STATIONS_KEY : RECENT_TRAINS_KEY);
    if (!recents.length) {
      this.hide();
      return;
    }
    this.items = recents;
    this.activeIndex = -1;
    this._renderList(recents, 'Recent Searches');
  }

  async search(query) {
    const spotDate = this.kind === 'train' ? (document.getElementById('dash-spot-date')?.value || '') : '';
    const cacheKey = `${this.kind}:${query.toLowerCase()}:${spotDate}`;
    if (clientAutocompleteCache.has(cacheKey)) {
      const cached = clientAutocompleteCache.get(cacheKey);
      this.items = cached;
      this.activeIndex = this.items.length > 0 ? 0 : -1;
      this._renderList(this.items, null);
      return;
    }

    if (Date.now() < autocompleteRateLimitUntil) {
      this.dropdown.innerHTML = `<div class="px-3.5 py-2.5 text-xs text-amber-700 dark:text-amber-300">${escapeHtml(autocompleteRateLimitMsg || 'Rate limit reached. Enter 4/5-digit train # or station code directly.')}</div>`;
      this.dropdown.classList.remove('hidden');
      return;
    }

    if (this.abortController) this.abortController.abort();
    this.abortController = new AbortController();

    this.dropdown.innerHTML = `<div class="px-3.5 py-2.5 text-xs text-slate-500 dark:text-slate-400 flex items-center gap-2"><span class="animate-spin">◌</span><span>Searching ${this.kind === 'station' ? 'stations' : 'trains'}...</span></div>`;
    this.dropdown.classList.remove('hidden');

    const dateParam = spotDate ? `&date=${encodeURIComponent(spotDate)}` : '';
    const url = this.kind === 'station'
      ? `/api/stations/search?q=${encodeURIComponent(query)}&limit=10`
      : `/api/trains/search?q=${encodeURIComponent(query)}&limit=10${dateParam}`;

    try {
      const res = await fetch(url, { signal: this.abortController.signal });
      const data = await res.json();
      if (!res.ok) {
        if (res.status === 429) {
          const retrySec = Number(res.headers.get('Retry-After')) || 30;
          autocompleteRateLimitUntil = Date.now() + retrySec * 1000;
          autocompleteRateLimitMsg = data.error || 'RailRadar API limit reached. Enter 4/5-digit train # or station code directly.';
        }
        this.dropdown.innerHTML = `<div class="px-3.5 py-2.5 text-xs text-amber-700 dark:text-amber-300">${escapeHtml(data.error || 'Search failed')}</div>`;
        return;
      }
      this.items = Array.isArray(data) ? data : [];
      clientAutocompleteCache.set(cacheKey, this.items);
      this.activeIndex = this.items.length > 0 ? 0 : -1;
      this._renderList(this.items, null);
    } catch (err) {
      if (err.name !== 'AbortError') {
        this.dropdown.innerHTML = `<div class="px-3.5 py-2.5 text-xs text-rose-500">Network error while searching</div>`;
      }
    }
  }

  _renderList(items, headerLabel) {
    this.dropdown.innerHTML = '';
    if (headerLabel) {
      const hdr = document.createElement('div');
      hdr.className = 'px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-500 bg-slate-50 dark:bg-slate-950/70';
      hdr.textContent = headerLabel;
      this.dropdown.appendChild(hdr);
    }

    if (!items.length) {
      const empty = document.createElement('div');
      empty.className = 'px-3.5 py-2.5 text-xs text-slate-500 dark:text-slate-400';
      empty.textContent = `No matching ${this.kind}s found.`;
      this.dropdown.appendChild(empty);
      this.dropdown.classList.remove('hidden');
      return;
    }

    items.forEach((item, idx) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.dataset.acIndex = String(idx);
      btn.className = 'w-full text-left px-3.5 py-2.5 hover:bg-slate-100 dark:hover:bg-slate-800/90 transition flex items-center justify-between gap-2 text-xs';

      if (this.kind === 'station') {
        btn.innerHTML = `
          <div class="truncate">
            <span class="font-semibold text-slate-900 dark:text-white">${escapeHtml(item.station_name)}</span>
          </div>
          <span class="shrink-0 px-2 py-0.5 rounded bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/30 font-mono font-bold">${escapeHtml(item.station_code)}</span>
        `;
      } else {
        const routeText = (item.source_code && item.destination_code)
          ? `${escapeHtml(item.source_code)} → ${escapeHtml(item.destination_code)}`
          : '';
        const daysText = Array.isArray(item.run_days) && item.run_days.length
          ? item.run_days.slice(0, 7).map((d) => escapeHtml(d)).join(', ')
          : '';
        btn.innerHTML = `
          <div class="min-w-0">
            <div class="flex items-center gap-2">
              <span class="px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/30 font-mono font-bold">${escapeHtml(item.train_number)}</span>
              <span class="font-semibold text-slate-900 dark:text-white truncate">${escapeHtml(item.train_name)}</span>
            </div>
            ${(routeText || daysText) ? `<div class="text-[10px] text-slate-500 dark:text-slate-400 mt-0.5 font-mono">${routeText}${routeText && daysText ? ' • ' : ''}${daysText}</div>` : ''}
          </div>
        `;
      }

      btn.addEventListener('mousedown', (e) => {
        e.preventDefault();
        this.selectItem(item);
      });
      this.dropdown.appendChild(btn);
    });

    this.dropdown.classList.remove('hidden');
    this._highlightActive();
  }

  _highlightActive() {
    const rows = this.dropdown.querySelectorAll('[data-ac-index]');
    rows.forEach((row) => {
      const active = Number(row.dataset.acIndex) === this.activeIndex;
      row.classList.toggle('bg-slate-100', active);
      row.classList.toggle('dark:bg-slate-800', active);
    });
  }

  selectItem(item) {
    this.selectedItem = item;
    if (this.kind === 'station') {
      this.input.value = `${item.station_name} (${item.station_code})`;
      saveRecentStation(item);
    } else {
      this.input.value = `${item.train_number} - ${item.train_name}`;
      saveRecentTrain(item);
    }
    this._syncClearBtn();
    this.hide();
    this.onSelect(item);
  }

  setStationValue(code, name) {
    if (!code && !name) {
      this.clear();
      return;
    }
    this.selectedItem = { station_code: code, station_name: name || code };
    this.input.value = name && name !== code ? `${name} (${code})` : code;
    this._syncClearBtn();
  }

  getQueryValue() {
    if (!this.input) return '';
    if (this.kind === 'station') {
      if (this.selectedItem && this.selectedItem.station_code) return this.selectedItem.station_code;
      const raw = this.input.value.trim();
      const parenMatch = raw.match(/\(([A-Za-z]{2,5})\)$/);
      return parenMatch ? parenMatch[1].toUpperCase() : raw;
    }
    if (this.selectedItem && this.selectedItem.train_number) return this.selectedItem.train_number;
    const raw = this.input.value.trim();
    const leadDigits = raw.match(/^(\d{4,5})\b/);
    return leadDigits ? leadDigits[1] : raw;
  }

  clear() {
    this.selectedItem = null;
    this.input.value = '';
    this._syncClearBtn();
    this.hide();
  }

  hide() {
    this.dropdown.classList.add('hidden');
  }
}

let acControllers = {};

function initAutocompletes() {
  acControllers = {
    from: new SearchAutocomplete({
      inputId: 'dash-from-input',
      dropdownId: 'dash-from-dropdown',
      clearBtnId: 'dash-from-clear',
      wrapperId: 'wrap-from-station',
      kind: 'station',
    }),
    to: new SearchAutocomplete({
      inputId: 'dash-to-input',
      dropdownId: 'dash-to-dropdown',
      clearBtnId: 'dash-to-clear',
      wrapperId: 'wrap-to-station',
      kind: 'station',
      onSubmitRaw: () => searchBetweenStationsDashboard(),
    }),
    train: new SearchAutocomplete({
      inputId: 'dash-train-input',
      dropdownId: 'dash-train-dropdown',
      clearBtnId: 'dash-train-clear',
      wrapperId: 'wrap-spot-train',
      kind: 'train',
      onSubmitRaw: () => spotTrainDashboard(),
    }),
    targetStation: new SearchAutocomplete({
      inputId: 'dash-station-input',
      dropdownId: 'dash-station-dropdown',
      clearBtnId: 'dash-station-clear',
      wrapperId: 'wrap-target-station',
      kind: 'station',
      onSubmitRaw: () => spotTrainDashboard(),
    }),
    directStation: new SearchAutocomplete({
      inputId: 'station-input',
      dropdownId: 'direct-station-dropdown',
      clearBtnId: 'direct-station-clear',
      wrapperId: 'wrap-direct-station',
      kind: 'station',
      onSubmitRaw: () => fetchTrainData(),
    }),
  };
}

function swapFromToStations() {
  const prevFromItem = acControllers.from.selectedItem;
  const prevFromVal = acControllers.from.input.value;
  const prevToItem = acControllers.to.selectedItem;
  const prevToVal = acControllers.to.input.value;

  acControllers.from.selectedItem = prevToItem;
  acControllers.from.input.value = prevToVal;
  acControllers.from._syncClearBtn();

  acControllers.to.selectedItem = prevFromItem;
  acControllers.to.input.value = prevFromVal;
  acControllers.to._syncClearBtn();
}
