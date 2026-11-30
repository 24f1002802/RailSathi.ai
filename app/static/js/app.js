/* app.js — Normal View Router, Shared SVG Icons, Top-Bottom Active Sync, and App Initialization */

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
    topPill.className = `inline-flex items-center gap-1.5 px-2.5 sm:px-3.5 py-1.5 rounded-full border text-xs font-bold transition min-w-0 max-w-[46vw] sm:max-w-xs ${meta.badgeClass}`;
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

  const dockActiveMap = [
    ['dock-search-btn', ['home', 'results', 'train'].includes(activePage)],
    ['dock-book-btn', activePage === 'booking'],
    ['dock-voice-btn', activePage === 'voice-chat'],
    ['dock-hotel-btn', activePage === 'utility' && currentUtilityTab === 'hotel'],
    ['dock-hospital-btn', activePage === 'utility' && currentUtilityTab === 'hospital'],
    ['dock-food-btn', activePage === 'utility' && currentUtilityTab === 'food'],
    ['dock-share-btn', activePage === 'share-complaint'],
    ['dock-support-bot-btn', activePage === 'support-bot'],
    ['dock-settings-btn', activePage === 'utility' && currentUtilityTab === 'settings'],
  ];

  const baseDock = 'dock-item snap-start shrink-0 flex flex-col items-center justify-center gap-0.5 py-1.5 px-2.5 rounded-xl focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 transition';
  dockActiveMap.forEach(([id, isActive]) => {
    const el = document.getElementById(id);
    if (!el) return;
    if (isActive) {
      el.className = `${baseDock} bg-sky-600 text-white shadow-md shadow-sky-600/25`;
      el.setAttribute('aria-current', 'page');
      if (typeof el.scrollIntoView === 'function') {
        el.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' });
      }
    } else {
      el.className = `${baseDock} hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200`;
      el.removeAttribute('aria-current');
    }
  });
}

function showPage(pageName, { pushHash = true } = {}) {
  const target = PAGES.includes(pageName) ? pageName : 'home';
  if (CORE_PAGES.includes(currentPage) && !CORE_PAGES.includes(target)) {
    previousCorePage = currentPage;
  }
  currentPage = target;

  Object.entries(PAGE_ELEMENT_IDS).forEach(([pageKey, elId]) => {
    const el = document.getElementById(elId);
    if (el) el.classList.toggle('hidden', pageKey !== target);
  });

  updateNavAndDockHighlights(target);

  if (target !== 'train' && autoRefreshTimer) {
    clearInterval(autoRefreshTimer);
    autoRefreshTimer = null;
    const chk = document.getElementById('auto-refresh-toggle');
    if (chk) chk.checked = false;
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
  applyTheme(currentThemeMode);
  if (typeof setAppLanguage === 'function') setAppLanguage(currentAppLang);
  refreshEntitlement();
  showPage((window.location.hash || '').replace(/^#\/?/, '') || 'home', { pushHash: false });
});
