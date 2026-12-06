/* state.js — Shared application state, storage keys, language & booked ticket helpers */

const PAGE_ELEMENT_IDS = {
  home: 'page-home',
  results: 'page-results',
  train: 'page-train',
  'voice-chat': 'page-voice-chat',
  booking: 'booking-modal',
  utility: 'utility-modal',
  'share-complaint': 'share-complaint-modal',
  'support-bot': 'support-bot-modal',
  auth: 'auth-modal',
  subscription: 'subscription-modal',
  'wake-alarm': 'wake-alarm-modal',
  'call-status': 'call-status-modal',
};
const PAGES = Object.keys(PAGE_ELEMENT_IDS);
const CORE_PAGES = ['home', 'results', 'train', 'voice-chat'];

const APP_LANG_TO_BCP47 = {
  en: 'en-IN',
  hi: 'hi-IN',
  hinglish: 'hi-IN',
  bn: 'bn-IN',
  ta: 'ta-IN',
  te: 'te-IN',
  mr: 'mr-IN',
  gu: 'gu-IN',
  kn: 'kn-IN',
  ml: 'ml-IN',
  pa: 'pa-IN',
  od: 'od-IN',
};

const AUTH_TOKEN_KEY = 'railsaathi_auth_token';
const GOOGLE_ACCOUNTS_KEY = 'railsaathi_google_accounts';
const GOOGLE_DISMISSED_EMAILS_KEY = 'railsaathi_dismissed_google_emails';
const THEME_KEY = 'railsaathi_theme';
const APP_LANG_KEY = 'railsaathi_lang';
const RECENT_STATIONS_KEY = 'railsaathi_recent_stations';
const RECENT_TRAINS_KEY = 'railsaathi_recent_trains';
const BOOKED_TICKETS_KEY = 'railsaathi_booked_tickets';
const WAKE_ALARMS_KEY = 'railsaathi_wake_alarms';
const OFFLINE_TRAINS_CACHE_KEY = 'railsaathi_offline_trains_cache';

let currentPage = 'home';
let previousCorePage = 'home';
let currentUtilityTab = 'hotel';

const VIEW_ICON_PATHS = {
  home: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h4v-6h4v6h4a1 1 0 0 0 1-1V9.5"/></svg>',
  contact: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.127.96.361 1.903.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.907.339 1.85.573 2.81.7A2 2 0 0 1 22 16.92z"/></svg>',
  call: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15.05 5A5 5 0 0 1 19 8.95M15.05 1A9 9 0 0 1 23 8.94m-1 7.98v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.127.96.361 1.903.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.907.339 1.85.573 2.81.7A2 2 0 0 1 22 16.92z"/></svg>',
  search: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
  results: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="3" width="16" height="15" rx="3"/><path d="M4 11h16"/><circle cx="8" cy="15" r="1"/><circle cx="16" cy="15" r="1"/><path d="m8 21 2-3m4 0 2 3"/></svg>',
  train: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="3" width="16" height="15" rx="3"/><path d="M4 11h16"/><circle cx="8" cy="15" r="1"/><circle cx="16" cy="15" r="1"/><path d="m8 21 2-3m4 0 2 3"/></svg>',
  book: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 9V7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2a2 2 0 0 0 0-4Z"/><path d="M13 5v2m0 4v2m0 4v2"/></svg>',
  voice: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="22"/></svg>',
  hotel: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7v11m0-4h18m0 4v-6a2 2 0 0 0-2-2H7"/><circle cx="7" cy="10" r="2"/></svg>',
  share: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="m8.6 13.5 6.8 4M15.4 6.5l-6.8 4"/></svg>',
  chatbot: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a8 8 0 0 1-8 8H4l-1 2V12a8 8 0 1 1 18 0Z"/><path d="M8 12h.01M12 12h.01M16 12h.01"/></svg>',
  settings: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z"/></svg>',
  auth: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M20 21a8 8 0 0 0-16 0"/></svg>',
  subscription: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m12 3 2.2 4.5 5 .7-3.6 3.5.8 5-4.4-2.3-4.4 2.3.8-5L4.8 8.2l5-.7L12 3Z"/></svg>',
  alarm: '<svg class="w-4 h-4 sm:w-[18px] sm:h-[18px] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="13" r="8"/><path d="M12 9v4l2 2"/><path d="M5 3 2 6M22 6l-3-3"/></svg>',
};

const ACTIVE_VIEW_META = {
  home: { iconKey: 'home', label: 'Home', subtitle: 'Voice & Train Search', badgeClass: 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30' },
  results: { iconKey: 'results', label: 'Train Results', subtitle: 'Matching Trains', badgeClass: 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30' },
  train: { iconKey: 'train', label: 'Live Train', subtitle: 'GPS & Route Timeline', badgeClass: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30' },
  booking: { iconKey: 'book', label: 'Tickets', subtitle: 'Booked & Ticket History', badgeClass: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30' },
  'voice-chat': { iconKey: 'voice', label: 'Rail.ai Voice', subtitle: 'Voice Assistant', badgeClass: 'bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border-indigo-500/30' },
  hotel: { iconKey: 'hotel', label: 'Hotel', subtitle: 'Stays Near Station', badgeClass: 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30' },
  settings: { iconKey: 'settings', label: 'Settings', subtitle: 'Language, Theme & Voice', badgeClass: 'bg-slate-500/15 text-slate-700 dark:text-slate-200 border-slate-500/30' },
  'share-complaint': { iconKey: 'share', label: 'Share / Complain', subtitle: 'Journey Post & Grievance', badgeClass: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30' },
  'support-bot': { iconKey: 'chatbot', label: 'Rail Care', subtitle: 'Passenger Care & Utilities', badgeClass: 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30' },
  auth: { iconKey: 'auth', label: 'Account', subtitle: 'Passenger Profile', badgeClass: 'bg-slate-500/15 text-slate-700 dark:text-slate-200 border-slate-500/30' },
  subscription: { iconKey: 'subscription', label: 'RailSaathi Pro', subtitle: 'Subscription Plans', badgeClass: 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30' },
  'wake-alarm': { iconKey: 'alarm', label: 'Wake-Up Alarm', subtitle: 'Pro GPS & ETA Alert', badgeClass: 'bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30' },
  'call-status': { iconKey: 'call', label: 'Call Status', subtitle: 'Phone Call Train Status', badgeClass: 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30' },
};

function getActiveViewKey(page, utilityTab) {
  return page === 'utility' ? (utilityTab || 'hotel') : page;
}
let currentThemeMode = localStorage.getItem(THEME_KEY) || 'system';
let currentAppLang = localStorage.getItem(APP_LANG_KEY) || 'en';
let authToken = localStorage.getItem(AUTH_TOKEN_KEY) || '';
let currentEntitlement = null;
let authModalTab = 'login';
let pendingCheckoutPlan = null;

let currentSpokenText = '';
let activeSessionId = null;
let mediaRecorder = null;
let recordedChunks = [];
let isRecording = false;
let micAudioCtx = null;
let micSilenceTimer = null;

let currentBetweenResponse = null;
let currentTrainPageData = null;
let currentVoiceTrainData = null;
let currentTrackContext = null;
let autoRefreshTimer = null;
let chatHasMessages = false;

const leafletInstances = { td: null, vc: null };
const leafletMarkers = { td: null, vc: null };
const leafletTileLayers = { td: null, vc: null };

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function getRecent(key) {
  try {
    const raw = localStorage.getItem(key);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch (e) {
    return [];
  }
}

function saveRecentStation(item) {
  if (!item || !item.station_code) return;
  try {
    const list = getRecent(RECENT_STATIONS_KEY).filter((x) => x.station_code !== item.station_code);
    list.unshift({ station_code: item.station_code, station_name: item.station_name || item.station_code });
    localStorage.setItem(RECENT_STATIONS_KEY, JSON.stringify(list.slice(0, 6)));
  } catch (e) {}
}

function saveRecentTrain(item) {
  if (!item || !item.train_number) return;
  try {
    const existing = getRecent(RECENT_TRAINS_KEY).find((x) => x.train_number === item.train_number);
    const list = getRecent(RECENT_TRAINS_KEY).filter((x) => x.train_number !== item.train_number);
    list.unshift({
      train_number: item.train_number,
      train_name: item.train_name || existing?.train_name || `Train ${item.train_number}`,
      source_code: item.source_code || existing?.source_code || null,
      destination_code: item.destination_code || existing?.destination_code || null,
      target_station: item.target_station || existing?.target_station || null,
    });
    localStorage.setItem(RECENT_TRAINS_KEY, JSON.stringify(list.slice(0, 5)));
  } catch (e) {}
  if (typeof renderHomeRecentTrains === 'function') renderHomeRecentTrains();
}

function clearRecentHistory() {
  try {
    localStorage.removeItem(RECENT_STATIONS_KEY);
    localStorage.removeItem(RECENT_TRAINS_KEY);
  } catch (e) {}
  if (typeof renderHomeRecentTrains === 'function') renderHomeRecentTrains();
}

const _TICKET_PLACEHOLDER_WORDS = new Set([
  'origin', 'destination', 'source', 'from', 'to', 'station', 'city',
  'address', 'unknown', 'n/a', 'na', 'null', 'none', 'tbd', 'tba', 'train',
  'scanned passenger', 'coach / seat', '-', '--', '---',
]);

function isValidTicketRecord(t) {
  if (!t || typeof t !== 'object') return false;
  const trainNo = String(t.trainNumber || '').trim();
  if (!/^\d{4,5}$/.test(trainNo) || /^0{4,5}$/.test(trainNo)) return false;
  const fromSt = String(t.fromStation || '').trim();
  const toSt = String(t.toStation || '').trim();
  if (!/[A-Za-z]{2,}/.test(fromSt) || !/[A-Za-z]{2,}/.test(toSt)) return false;
  if (_TICKET_PLACEHOLDER_WORDS.has(fromSt.toLowerCase()) || _TICKET_PLACEHOLDER_WORDS.has(toSt.toLowerCase())) {
    return false;
  }
  if (fromSt.toLowerCase() === toSt.toLowerCase()) return false;
  return true;
}

function getBookedTickets() {
  const rawList = getRecent(BOOKED_TICKETS_KEY);
  const cleanList = rawList.filter((t) => isValidTicketRecord(t));
  if (cleanList.length !== rawList.length) {
    try {
      localStorage.setItem(BOOKED_TICKETS_KEY, JSON.stringify(cleanList));
    } catch (e) {}
  }
  return cleanList;
}

function getActiveBookedTickets() {
  return getBookedTickets().filter((t) => t && t.status !== 'CANCELLED');
}

function saveBookedTicket(ticket) {
  if (!isValidTicketRecord(ticket)) return false;
  try {
    const list = getBookedTickets().filter((t) => t.pnr !== ticket.pnr);
    list.unshift(ticket);
    localStorage.setItem(BOOKED_TICKETS_KEY, JSON.stringify(list.slice(0, 15)));
    return true;
  } catch (e) {
    return false;
  }
}

function updateBookedTicket(pnr, patch) {
  try {
    const list = getBookedTickets().map((t) => (
      t.pnr === pnr ? { ...t, ...patch } : t
    ));
    localStorage.setItem(BOOKED_TICKETS_KEY, JSON.stringify(list));
  } catch (e) {}
}

function cancelBookedTicket(pnr) {
  updateBookedTicket(pnr, { status: 'CANCELLED', cancelledAt: new Date().toISOString() });
}

function removeBookedTicket(pnr) {
  try {
    const list = getBookedTickets().filter((t) => t.pnr !== pnr);
    localStorage.setItem(BOOKED_TICKETS_KEY, JSON.stringify(list));
  } catch (e) {}
}
