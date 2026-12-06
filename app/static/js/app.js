/* app.js — Normal View Router, Shared SVG Icons, Top-Bottom Active Sync, and App Initialization */

let returnToContactUs = false;

function renderAllSharedIcons() {
  document.querySelectorAll('[data-view-icon]').forEach((el) => {
    const key = el.dataset.viewIcon;
    if (VIEW_ICON_PATHS[key]) el.innerHTML = VIEW_ICON_PATHS[key];
  });
}

function updateNavAndDockHighlights(activePage) {
  const viewKey = getActiveViewKey(activePage, currentUtilityTab);
  const meta = ACTIVE_VIEW_META[viewKey] || ACTIVE_VIEW_META.home;

  const topPill = document.getElementById('top-active-view');
  const topIcon = document.getElementById('top-active-icon');
  const topLabel = document.getElementById('top-active-label');
  if (topPill) {
    topPill.className = `hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border text-xs font-bold transition min-w-0 max-w-xs ${meta.badgeClass}`;
  }
  if (topIcon && VIEW_ICON_PATHS[meta.iconKey]) {
    topIcon.innerHTML = VIEW_ICON_PATHS[meta.iconKey];
  }
  if (topLabel) {
    topLabel.textContent = meta.label;
  }

  if (activePage === 'utility') {
    const utilIcon = document.getElementById('util-header-icon');
    const utilTitle = document.getElementById('util-header-title');
    const utilSub = document.getElementById('util-header-subtitle');
    if (utilIcon && VIEW_ICON_PATHS[meta.iconKey]) utilIcon.innerHTML = VIEW_ICON_PATHS[meta.iconKey];
    if (utilTitle) utilTitle.textContent = meta.label;
    if (utilSub) utilSub.textContent = meta.subtitle;
  }

  const isContactContext = activePage === 'support-bot'
    || (['utility', 'share-complaint'].includes(activePage) && returnToContactUs);
  const dockActiveMap = [
    ['dock-home-btn', ['home', 'results', 'train', 'voice-chat'].includes(activePage) || (['utility', 'share-complaint'].includes(activePage) && !returnToContactUs)],
    ['dock-book-btn', activePage === 'booking'],
    ['dock-call-btn', activePage === 'call-status'],
    ['dock-contact-btn', isContactContext],
  ];

  const baseDock = 'dock-item flex flex-col items-center justify-center gap-0.5 py-2 px-3 rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 transition';
  dockActiveMap.forEach(([id, isActive]) => {
    const el = document.getElementById(id);
    if (!el) return;
    if (isActive) {
      el.className = `${baseDock} bg-gradient-to-r from-sky-600 to-indigo-600 text-white shadow-lg shadow-sky-600/25`;
      el.setAttribute('aria-current', 'page');
    } else {
      el.className = `${baseDock} hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200`;
      el.removeAttribute('aria-current');
    }
  });
}

function toggleRailAiDrawer() {
  const drawer = document.getElementById('rail-ai-drawer');
  const toggleBtn = document.getElementById('rail-ai-toggle-btn');
  const iconEl = document.getElementById('rail-ai-icon');
  if (!drawer) return;
  const willOpen = drawer.classList.contains('hidden');
  drawer.classList.toggle('hidden', !willOpen);
  if (toggleBtn) toggleBtn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
  if (iconEl) iconEl.textContent = willOpen ? '✕' : '🎤';
  if (willOpen) {
    const limitReached = typeof currentEntitlement !== 'undefined'
      && currentEntitlement
      && currentEntitlement.plan !== 'pro'
      && !currentEntitlement.ai_voice_allowed;
    if (typeof updateAuthAndPlanUi === 'function') updateAuthAndPlanUi();
    if (!limitReached && typeof startRailAiVoice === 'function') {
      startRailAiVoice();
    } else if (limitReached) {
      const pill = document.getElementById('rail-ai-status-pill');
      if (pill) pill.textContent = 'Limit Reached';
    }
  } else if (typeof stopRailAiVoice === 'function') {
    stopRailAiVoice(true);
  }
}

function closeRailAiDrawer() {
  const drawer = document.getElementById('rail-ai-drawer');
  const toggleBtn = document.getElementById('rail-ai-toggle-btn');
  const iconEl = document.getElementById('rail-ai-icon');
  if (drawer) drawer.classList.add('hidden');
  if (toggleBtn) toggleBtn.setAttribute('aria-expanded', 'false');
  if (iconEl) iconEl.textContent = '🎤';
  if (typeof stopRailAiVoice === 'function') stopRailAiVoice(true);
}

document.addEventListener('click', (e) => {
  const corner = document.getElementById('rail-ai-corner');
  const drawer = document.getElementById('rail-ai-drawer');
  if (corner && drawer && !drawer.classList.contains('hidden') && !corner.contains(e.target)) {
    closeRailAiDrawer();
  }
});

function showPage(pageName, { pushHash = true } = {}) {
  const target = PAGES.includes(pageName) ? pageName : 'home';
  if (CORE_PAGES.includes(currentPage) && !CORE_PAGES.includes(target)) {
    previousCorePage = currentPage;
  }
  if (currentPage === 'support-bot' && (target === 'utility' || target === 'share-complaint')) {
    returnToContactUs = true;
  } else if (target !== 'utility' && target !== 'share-complaint') {
    returnToContactUs = false;
  }
  currentPage = target;
  closeRailAiDrawer();

  Object.entries(PAGE_ELEMENT_IDS).forEach(([pageKey, elId]) => {
    const el = document.getElementById(elId);
    if (el) el.classList.toggle('hidden', pageKey !== target);
  });

  updateNavAndDockHighlights(target);

  const railAiCorner = document.getElementById('rail-ai-corner');
  if (railAiCorner) {
    railAiCorner.classList.toggle('hidden', target === 'call-status' || target === 'voice-chat');
  }

  if (target !== 'train' && autoRefreshTimer) {
    clearInterval(autoRefreshTimer);
    autoRefreshTimer = null;
    const chk = document.getElementById('auto-refresh-toggle');
    if (chk) chk.checked = false;
  }

  if (target === 'home' && typeof renderHomeRecentTrains === 'function') {
    renderHomeRecentTrains();
  }
  if (target === 'train' && leafletInstances.td) {
    setTimeout(() => leafletInstances.td.invalidateSize(), 150);
  }
  if (target === 'voice-chat' && leafletInstances.vc) {
    setTimeout(() => leafletInstances.vc.invalidateSize(), 150);
  }

  if (pushHash && CORE_PAGES.includes(target)) {
    const expectedHash = `#/${target}`;
    if (window.location.hash !== expectedHash) {
      window.location.hash = expectedHash;
    }
  }
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function returnFromPanelPage() {
  if (returnToContactUs && typeof openSupportBotModal === 'function') {
    returnToContactUs = false;
    openSupportBotModal();
    return;
  }
  const dest = CORE_PAGES.includes(previousCorePage) ? previousCorePage : 'home';
  navigateTo(dest);
}

function navigateTo(pageName) {
  if (pageName === 'results' && !currentBetweenResponse) {
    showPage('home');
    return;
  }
  if (pageName === 'train' && !currentTrainPageData) {
    showPage('home');
    return;
  }
  showPage(pageName, { pushHash: true });
}

window.addEventListener('hashchange', () => {
  const hashPage = (window.location.hash || '').replace(/^#\/?/, '') || 'home';
  if (hashPage === 'results' && !currentBetweenResponse) {
    showPage('home', { pushHash: false });
  } else if (hashPage === 'train' && !currentTrainPageData) {
    showPage('home', { pushHash: false });
  } else {
    showPage(hashPage, { pushHash: false });
  }
});

function renderHomeRecentTrains() {
  const listEl = document.getElementById('home-recent-trains-list');
  const clearBtn = document.getElementById('home-recent-clear-btn');
  if (!listEl) return;

  const recents = (typeof getRecent === 'function' ? getRecent(RECENT_TRAINS_KEY) : []).slice(0, 5);
  if (clearBtn) clearBtn.classList.toggle('hidden', recents.length === 0);

  if (!recents.length) {
    listEl.innerHTML = '<div class="col-span-full text-xs text-slate-500 dark:text-slate-400 py-1">No recent train searches yet — search a train above to see your last 5 trains here.</div>';
    return;
  }

  listEl.innerHTML = recents.map((item) => {
    const route = item.source_code && item.destination_code
      ? `${item.source_code} → ${item.destination_code}`
      : (item.target_station ? `Station: ${item.target_station}` : 'Live GPS & Route');
    const stCode = item.target_station || '';
    return `
      <div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 hover:border-sky-500/60 transition flex flex-col justify-between gap-2">
        <button type="button" onclick="openTrainDetailPage('${escapeHtml(item.train_number)}', '${escapeHtml(stCode)}', { fromResults: false })"
          class="text-left min-w-0 space-y-0.5 focus:outline-none">
          <div class="flex items-center gap-1.5">
            <span class="px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-700 dark:text-sky-300 font-mono text-[11px] font-bold">${escapeHtml(item.train_number)}</span>
            <span class="text-[10px] text-slate-500 dark:text-slate-400 truncate">${escapeHtml(route)}</span>
          </div>
          <div class="font-bold text-slate-900 dark:text-white truncate">${escapeHtml(item.train_name || `Train ${item.train_number}`)}</div>
        </button>
        <div class="flex items-center justify-between gap-1.5 pt-1 border-t border-slate-200/70 dark:border-slate-800/70">
          <button type="button" onclick="openTrainDetailPage('${escapeHtml(item.train_number)}', '${escapeHtml(stCode)}', { fromResults: false })"
            class="text-[11px] font-semibold text-sky-600 dark:text-sky-400 hover:underline">Track →</button>
          <button type="button" onclick="openTicketBookingModal({ train_number: '${escapeHtml(item.train_number)}', train_name: ${escapeHtml(JSON.stringify(item.train_name || ''))}, from_station: '${escapeHtml(item.source_code || '')}', to_station: '${escapeHtml(item.target_station || item.destination_code || '')}' })"
            class="px-2 py-0.5 rounded-md bg-emerald-600 hover:bg-emerald-500 text-white text-[10px] font-bold">🎫 Book</button>
        </div>
      </div>
    `;
  }).join('');
}

document.addEventListener('DOMContentLoaded', () => {
  const audioPlayer = document.getElementById('sarvam-audio-player');
  const waveform = document.getElementById('waveform');
  if (audioPlayer && waveform) {
    audioPlayer.addEventListener('play', () => waveform.classList.add('wave-active'));
    audioPlayer.addEventListener('pause', () => waveform.classList.remove('wave-active'));
    audioPlayer.addEventListener('ended', () => waveform.classList.remove('wave-active'));
  }

  const paceSlider = document.getElementById('pace-slider');
  if (paceSlider) {
    paceSlider.addEventListener('input', (e) => {
      const pv = document.getElementById('pace-val');
      if (pv) pv.textContent = `${e.target.value}x`;
    });
  }

  renderAllSharedIcons();
  initAutocompletes();
  renderHomeRecentTrains();
  applyTheme(currentThemeMode);
  if (typeof setAppLanguage === 'function') setAppLanguage(currentAppLang);
  refreshEntitlement();
  if (typeof preloadGoogleAuthConfig === 'function') preloadGoogleAuthConfig();
  if (typeof initPwaAndOfflineHandlers === 'function') initPwaAndOfflineHandlers();
  if (typeof updateWakeAlarmIndicators === 'function') updateWakeAlarmIndicators();
  if (typeof ensureWakeAlarmTicker === 'function') ensureWakeAlarmTicker();
  showPage((window.location.hash || '').replace(/^#\/?/, '') || 'home', { pushHash: false });
});
