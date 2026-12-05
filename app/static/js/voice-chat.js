/* voice-chat.js — AI Voice Chatbot (Mic STT, Gemini NLU, Sarvam TTS & Browser Speech Fallback) */

function launchVoiceWithPrompt(promptText) {
  navigateTo('voice-chat');
  setAiPrompt(promptText);
  askAiAssistant();
}

function openVoiceAndStartMic() {
  navigateTo('voice-chat');
  setTimeout(() => {
    if (!isRecording) toggleMicRecording();
  }, 200);
}

function askVoiceAboutBetweenRoute() {
  if (!currentBetweenResponse) return;
  launchVoiceWithPrompt(`${currentBetweenResponse.from_station_name} se ${currentBetweenResponse.to_station_name} kaunsi train hai?`);
}

function askVoiceAboutCurrentTrain() {
  if (!currentTrainPageData) return;
  const stPart = currentTrainPageData.target_station
    ? ` ${currentTrainPageData.target_station.station_name} kab pahunchegi?`
    : ' kahan hai?';
  launchVoiceWithPrompt(`${currentTrainPageData.train_number}${stPart}`);
}

function setAiPrompt(text) {
  const input = document.getElementById('ai-text-input');
  if (input) input.value = text;
}

function appendChatMessage(role, text) {
  const box = document.getElementById('chat-history-box');
  if (!chatHasMessages) {
    box.innerHTML = '';
    chatHasMessages = true;
  }
  const row = document.createElement('div');
  row.className = role === 'user' ? 'text-right' : 'text-left';
  const bubble = document.createElement('span');
  bubble.className = role === 'user'
    ? 'inline-block bg-sky-500/15 text-sky-900 dark:text-sky-200 border border-sky-500/30 rounded-lg px-3 py-2 max-w-[90%] text-left'
    : 'inline-block bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-200 border border-slate-200 dark:border-slate-700 rounded-lg px-3 py-2 max-w-[90%] text-left shadow-sm';
  bubble.textContent = (role === 'user' ? 'You: ' : 'RailSaathi: ') + text;
  row.appendChild(bubble);
  box.appendChild(row);
  box.scrollTop = box.scrollHeight;
}

async function resetSession() {
  if (activeSessionId) {
    try {
      await fetch(`/api/assistant/session/${encodeURIComponent(activeSessionId)}`, { method: 'DELETE' });
    } catch (e) {}
  }
  activeSessionId = null;
  chatHasMessages = false;
  document.getElementById('session-id-label').textContent = 'new';
  document.getElementById('chat-history-box').innerHTML = '<div class="text-slate-400 dark:text-slate-500 text-center py-12">Speak a voice command or ask a question below to start.</div>';
  document.getElementById('vc-nlu-bar').classList.add('hidden');
  document.getElementById('vc-between-card').classList.add('hidden');
  document.getElementById('vc-target-card').classList.add('hidden');
  document.getElementById('vc-telemetry-card').classList.add('hidden');
  document.getElementById('vc-gps-card').classList.add('hidden');
  const vcActionCard = document.getElementById('vc-action-card');
  if (vcActionCard) vcActionCard.classList.add('hidden');
}

function stopMicUiAndRecorder() {
  const micBtn = document.getElementById('mic-btn');
  const micIcon = document.getElementById('mic-icon');
  const micLabel = document.getElementById('mic-label');
  const micStatus = document.getElementById('mic-status');

  isRecording = false;
  micIcon.textContent = '🎤';
  micLabel.textContent = 'Tap to Speak Voice Command';
  micStatus.classList.add('hidden');
  micBtn.className = 'w-full py-4 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 text-rose-700 dark:text-rose-200 border border-rose-500/40 font-bold text-base flex items-center justify-center space-x-2.5 transition';

  if (micSilenceTimer) {
    clearInterval(micSilenceTimer);
    micSilenceTimer = null;
  }
  if (micAudioCtx) {
    try { micAudioCtx.close(); } catch (e) {}
    micAudioCtx = null;
  }
  if (mediaRecorder && mediaRecorder.state !== 'inactive') mediaRecorder.stop();
}

async function toggleMicRecording() {
  const micBtn = document.getElementById('mic-btn');
  const micIcon = document.getElementById('mic-icon');
  const micLabel = document.getElementById('mic-label');
  const micStatus = document.getElementById('mic-status');
  const audioPlayer = document.getElementById('sarvam-audio-player');

  if (!isRecording) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      alert('Microphone recording is not supported in this browser.');
      return;
    }
    try {
      if (audioPlayer && !audioPlayer.paused) audioPlayer.pause();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      recordedChunks = [];
      mediaRecorder = new MediaRecorder(stream);
      mediaRecorder.ondataavailable = (e) => {
        if (e.data.size > 0) recordedChunks.push(e.data);
      };
      mediaRecorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const rawMime = mediaRecorder.mimeType || 'audio/webm';
        const baseMime = rawMime.split(';')[0].trim().toLowerCase() || 'audio/webm';
        const blob = new Blob(recordedChunks, { type: baseMime });
        if (blob.size === 0) {
          alert('No audio was captured from your microphone. Please try speaking again.');
          return;
        }
        await sendVoiceQuery(blob, baseMime);
      };
      mediaRecorder.start();
      isRecording = true;
      micIcon.textContent = '⏹️';
      micLabel.textContent = 'Stop Recording';
      micStatus.textContent = 'Listening...';
      micStatus.classList.remove('hidden');
      micBtn.className = 'w-full py-4 rounded-xl bg-rose-600 text-white font-bold text-base flex items-center justify-center space-x-2.5 shadow-lg shadow-rose-600/30 transition';

      const autoStopEnabled = document.getElementById('mic-autostop')?.checked;
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (autoStopEnabled && AudioCtx) {
        micAudioCtx = new AudioCtx();
        const source = micAudioCtx.createMediaStreamSource(stream);
        const analyser = micAudioCtx.createAnalyser();
        analyser.fftSize = 1024;
        source.connect(analyser);
        const dataArray = new Uint8Array(analyser.fftSize);
        let heardSpeech = false;
        let silenceStartMs = null;

        micSilenceTimer = setInterval(() => {
          if (!isRecording) return;
          analyser.getByteTimeDomainData(dataArray);
          let sumSq = 0;
          for (let i = 0; i < dataArray.length; i++) {
            const normalized = (dataArray[i] - 128) / 128;
            sumSq += normalized * normalized;
          }
          const rms = Math.sqrt(sumSq / dataArray.length);
          if (rms > 0.025) {
            heardSpeech = true;
            silenceStartMs = null;
            micStatus.textContent = 'Speaking detected...';
          } else if (heardSpeech) {
            if (!silenceStartMs) silenceStartMs = Date.now();
            if (Date.now() - silenceStartMs >= 1100) stopMicUiAndRecorder();
          }
        }, 100);
      }
    } catch (err) {
      alert(`Microphone permission denied or unavailable: ${err.message}`);
    }
  } else {
    stopMicUiAndRecorder();
  }
}

async function sendVoiceQuery(audioBlob, mimeType = 'audio/webm') {
  const btn = document.getElementById('ai-submit-btn');
  const micBtn = document.getElementById('mic-btn');
  const spinner = document.getElementById('ai-spinner');
  const label = document.getElementById('ai-btn-label');
  btn.disabled = true;
  micBtn.disabled = true;
  spinner.classList.remove('hidden');
  label.textContent = 'Transcribing & Processing Voice...';

  const extMap = { 'audio/webm': 'webm', 'video/webm': 'webm', 'audio/ogg': 'ogg', 'audio/mp4': 'mp4', 'audio/wav': 'wav', 'audio/mpeg': 'mp3' };
  const ext = extMap[mimeType] || 'webm';

  const form = new FormData();
  form.append('file', audioBlob, `mic_recording.${ext}`);
  form.append('include_audio', 'true');
  form.append('speaker', document.getElementById('sarvam-speaker').value);
  form.append('pace', document.getElementById('pace-slider').value);
  if (activeSessionId) form.append('session_id', activeSessionId);
  const langOverride = document.getElementById('sarvam-lang').value;
  if (langOverride) form.append('language_override', langOverride);

  try {
    const res = await fetch('/api/assistant/voice', { method: 'POST', headers: getAuthHeaders(), body: form });
    const data = await res.json();
    await refreshEntitlement();

    if (res.status === 402 || data.code === 'SUBSCRIPTION_REQUIRED') {
      document.getElementById('vc-paywall-banner').classList.remove('hidden');
      openSubscriptionModal();
      return;
    }
    if (!res.ok) {
      alert(`Voice Error (${data.code || res.status}): ${data.error || 'Voice request failed'}\n${data.details || ''}`);
      return;
    }
    document.getElementById('ai-text-input').value = data.user_text;
    handleAssistantResponse(data, data.user_text);
  } catch (err) {
    alert(`Voice network error: ${err.message}`);
  } finally {
    btn.disabled = false;
    micBtn.disabled = false;
    spinner.classList.add('hidden');
    label.textContent = 'Send Command to RailSaathi';
  }
}

function handleAssistantResponse(data, spokenInputText) {
  const audioPlayer = document.getElementById('sarvam-audio-player');
  if (data.session_id) {
    activeSessionId = data.session_id;
    document.getElementById('session-id-label').textContent = activeSessionId.slice(0, 8);
  }
  appendChatMessage('user', spokenInputText);
  appendChatMessage('assistant', data.reply_text);

  const nluBar = document.getElementById('vc-nlu-bar');
  nluBar.classList.remove('hidden');
  document.getElementById('vc-nlu-intent').textContent = data.parsed_intent.intent;
  document.getElementById('vc-nlu-train').textContent = data.parsed_intent.train_number || data.parsed_intent.train_name_query || 'None';
  document.getElementById('vc-nlu-station').textContent = data.parsed_intent.target_station || 'None';
  document.getElementById('vc-nlu-lang').textContent = `${data.parsed_intent.detected_language} → ${data.language_code}`;

  currentSpokenText = data.reply_text;
  document.getElementById('vc-reply-text').textContent = data.reply_text;

  const vcBetween = document.getElementById('vc-between-card');
  if (data.trains_between_data) {
    const b = data.trains_between_data;
    vcBetween.classList.remove('hidden');
    document.getElementById('vc-between-title').textContent = `${b.from_station_name} (${b.from_station_code}) → ${b.to_station_name} (${b.to_station_code})`;
    document.getElementById('vc-between-count').textContent = `${b.count} Train${b.count === 1 ? '' : 's'}`;
    const listEl = document.getElementById('vc-between-list');
    listEl.innerHTML = '';
    (b.trains || []).forEach((t) => {
      const dur = t.duration_minutes ? `${Math.floor(t.duration_minutes / 60)}h ${t.duration_minutes % 60}m` : '-';
      const row = document.createElement('div');
      row.className = 'p-3 rounded-xl bg-slate-50 dark:bg-slate-950/80 border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs';
      row.innerHTML = `
        <div class="min-w-0">
          <div class="font-bold text-slate-900 dark:text-white"><span class="text-sky-700 dark:text-sky-400 font-mono">${escapeHtml(t.train_number)}</span> ${escapeHtml(t.train_name)}</div>
          <div class="font-mono text-slate-500 dark:text-slate-400 mt-0.5">${escapeHtml(t.departure_time || '--:--')} → ${escapeHtml(t.arrival_time || '--:--')} • ${escapeHtml(dur)}</div>
        </div>
        <div class="flex items-center gap-1.5">
          <button type="button" class="vc-book-train-btn px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-semibold">🎫 Book</button>
          <button type="button" class="vc-ask-train-btn px-2.5 py-1 rounded-lg bg-sky-500/15 hover:bg-sky-500/25 text-sky-700 dark:text-sky-300 border border-sky-500/30 font-semibold">Ask Voice</button>
          <button type="button" class="vc-open-train-btn px-2.5 py-1 rounded-lg bg-slate-200 dark:bg-slate-800 hover:bg-slate-300 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 border border-slate-300 dark:border-slate-700 font-semibold">Full Map →</button>
        </div>
      `;
      row.querySelector('.vc-book-train-btn').onclick = () => {
        openTicketBookingModal({
          train_number: t.train_number,
          train_name: t.train_name,
          from_station: `${b.from_station_name} (${b.from_station_code})`,
          to_station: `${b.to_station_name} (${b.to_station_code})`,
        });
      };
      row.querySelector('.vc-ask-train-btn').onclick = () => {
        setAiPrompt(`${t.train_number} ${b.to_station_code} kab pahunchegi?`);
        askAiAssistant();
      };
      row.querySelector('.vc-open-train-btn').onclick = () => {
        openTrainDetailPage(t.train_number, b.to_station_code, { fromResults: false });
      };
      listEl.appendChild(row);
    });
  } else {
    vcBetween.classList.add('hidden');
  }

  const freshBadge = document.getElementById('vc-freshness-badge');
  if (data.train_data) {
    renderTrainDetailFor('vc', data.train_data);
    renderGpsMap('vc', data.train_data);
    document.getElementById('vc-source-tag').textContent = `Source: ${data.train_data.data_source}`;
    freshBadge.textContent = `${data.train_data.data_freshness} DATA`;
    freshBadge.className = data.train_data.data_freshness === 'LIVE'
      ? 'px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/30'
      : data.train_data.data_freshness === 'ESTIMATED'
        ? 'px-2.5 py-0.5 rounded-full text-xs font-semibold bg-sky-500/10 text-sky-700 dark:text-sky-400 border border-sky-500/30'
        : 'px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-500/10 text-rose-700 dark:text-rose-400 border border-rose-500/30';
  } else {
    document.getElementById('vc-telemetry-card').classList.add('hidden');
    document.getElementById('vc-target-card').classList.add('hidden');
    document.getElementById('vc-gps-card').classList.add('hidden');
    if (data.action_type) {
      document.getElementById('vc-source-tag').textContent = 'Source: RailSaathi Voice Booking / Order';
      freshBadge.textContent = 'CONFIRM ACTION';
    } else if (!data.trains_between_data) {
      document.getElementById('vc-source-tag').textContent = 'Source: Gemini NLU Clarification';
      freshBadge.textContent = 'CONVERSATION';
    } else {
      document.getElementById('vc-source-tag').textContent = 'Source: RailRadar Route Search';
      freshBadge.textContent = 'SCHEDULE';
    }
    freshBadge.className = 'px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700';
  }

  renderVoiceActionCard(data);

  const ttsStatus = document.getElementById('tts-status-text');
  if (data.tts_status === 'success' && data.audio_base64) {
    ttsStatus.textContent = `Sarvam AI Ready (${data.language_code}, ${data.audio_format})`;
    ttsStatus.className = 'text-emerald-600 dark:text-emerald-400 font-semibold';
    audioPlayer.src = `data:audio/${data.audio_format || 'wav'};base64,${data.audio_base64}`;
    audioPlayer.play().catch(() => {});
  } else {
    audioPlayer.removeAttribute('src');
    ttsStatus.textContent = `TTS ${data.tts_status}: ${data.tts_error || 'Audio disabled'}`;
    ttsStatus.className = 'text-amber-600 dark:text-amber-400';
  }
}

async function askAiAssistant() {
  const text = document.getElementById('ai-text-input').value.trim();
  if (!text) return;

  const btn = document.getElementById('ai-submit-btn');
  const spinner = document.getElementById('ai-spinner');
  const label = document.getElementById('ai-btn-label');

  btn.disabled = true;
  spinner.classList.remove('hidden');
  label.textContent = 'Understanding & Generating Voice...';

  const payload = {
    text,
    include_audio: true,
    speaker: document.getElementById('sarvam-speaker').value,
    pace: parseFloat(document.getElementById('pace-slider').value),
  };
  if (activeSessionId) payload.session_id = activeSessionId;
  const langOverride = document.getElementById('sarvam-lang').value;
  if (langOverride) payload.language_override = langOverride;

  try {
    const res = await fetch('/api/assistant/query', {
      method: 'POST',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    await refreshEntitlement();

    if (res.status === 402 || data.code === 'SUBSCRIPTION_REQUIRED') {
      document.getElementById('vc-paywall-banner').classList.remove('hidden');
      openSubscriptionModal();
      return;
    }
    if (!res.ok) {
      alert(`Assistant Error (${data.code || res.status}): ${data.error || 'Request failed'}\n${data.details || ''}`);
      return;
    }
    handleAssistantResponse(data, text);
  } catch (err) {
    alert(`Network error: ${err.message}`);
  } finally {
    btn.disabled = false;
    spinner.classList.add('hidden');
    label.textContent = 'Send Command to RailSaathi';
  }
}

async function speakSummaryText(text) {
  if (!text) return;
  currentSpokenText = text;
  // Free Browser Web Speech API for Guest / Free users; Sarvam Bulbul TTS for Pro subscribers
  if (!currentEntitlement || currentEntitlement.plan !== 'pro') {
    browserFallbackSpeak();
    return;
  }
  const audioPlayer = document.getElementById('sarvam-audio-player');
  try {
    const lang = document.getElementById('sarvam-lang').value || 'en-IN';
    const res = await fetch('/api/voice/tts', {
      method: 'POST',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        text,
        language_code: lang,
        speaker: document.getElementById('sarvam-speaker').value,
        pace: parseFloat(document.getElementById('pace-slider').value),
      }),
    });
    const data = await res.json();
    if (res.ok && data.audio_base64) {
      audioPlayer.src = `data:audio/${data.audio_format || 'wav'};base64,${data.audio_base64}`;
      audioPlayer.play().catch(() => browserFallbackSpeak());
      return;
    }
  } catch (e) {}
  browserFallbackSpeak();
}

function replayAudio() {
  const audioPlayer = document.getElementById('sarvam-audio-player');
  if (audioPlayer && audioPlayer.src) {
    audioPlayer.currentTime = 0;
    audioPlayer.play();
  }
}

function browserFallbackSpeak() {
  if (!currentSpokenText || !('speechSynthesis' in window)) return;
  const waveform = document.getElementById('waveform');
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(currentSpokenText);
  u.lang = document.getElementById('sarvam-lang')?.value || APP_LANG_TO_BCP47[currentAppLang] || 'en-IN';
  u.rate = parseFloat(document.getElementById('pace-slider')?.value || '1.0');
  u.onstart = () => waveform && waveform.classList.add('wave-active');
  u.onend = () => waveform && waveform.classList.remove('wave-active');
  window.speechSynthesis.speak(u);
}

// ---------------------------------------------------------------------------
// Voice AI Action Card (Confirm Ticket Booking by Voice)
// ---------------------------------------------------------------------------
let pendingVoiceAction = null;

function renderVoiceActionCard(data) {
  const card = document.getElementById('vc-action-card');
  const body = document.getElementById('vc-action-body');
  if (!card || !body) return;

  if (!data || !data.action_type || !data.action_data) {
    card.classList.add('hidden');
    pendingVoiceAction = null;
    return;
  }

  pendingVoiceAction = { type: data.action_type, data: { ...data.action_data } };
  card.classList.remove('hidden');

  if (data.action_type === 'book_ticket') {
    const d = pendingVoiceAction.data;
    const fare = (typeof CLASS_FARES_INR !== 'undefined' && CLASS_FARES_INR[d.travel_class]) ? CLASS_FARES_INR[d.travel_class] : 1150;
    body.innerHTML = `
      <div class="space-y-3 text-xs">
        <div class="flex items-center justify-between">
          <span class="font-bold uppercase tracking-wider text-emerald-600 dark:text-emerald-400">🎫 Confirm Voice Ticket Booking</span>
          <span class="font-mono font-bold text-emerald-700 dark:text-emerald-300">Fare: ₹${fare}</span>
        </div>
        <div class="grid grid-cols-2 gap-2 bg-slate-50 dark:bg-slate-950 p-3 rounded-xl border border-slate-200 dark:border-slate-800">
          <div><span class="text-slate-500 block">Train</span><strong>${escapeHtml(d.train_number || 'Select Train')}</strong></div>
          <div><span class="text-slate-500 block">Class &amp; Date</span><strong>${escapeHtml(d.travel_class)} • ${escapeHtml(d.travel_date)}</strong></div>
          <div><span class="text-slate-500 block">From</span><strong>${escapeHtml(d.from_station || 'Enter Origin')}</strong></div>
          <div><span class="text-slate-500 block">To</span><strong>${escapeHtml(d.to_station || 'Enter Destination')}</strong></div>
        </div>
        <div class="flex flex-wrap gap-2">
          <button type="button" onclick="confirmPendingVoiceAction()" class="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold">🎫 Book on IRCTC ↗</button>
          <button type="button" onclick="openTicketBookingModal(pendingVoiceAction.data)" class="px-4 py-2 rounded-xl bg-slate-200 dark:bg-slate-800 text-slate-800 dark:text-white font-semibold">✏️ Edit Details</button>
        </div>
      </div>
    `;
    return;
  }
}

function confirmPendingVoiceAction() {
  if (!pendingVoiceAction) return;
  if (pendingVoiceAction.type === 'book_ticket') {
    const d = pendingVoiceAction.data;
    openTicketBookingModal(d);
    if (d.from_station && d.to_station && d.train_number) {
      proceedToIrctcBooking();
    }
    return;
  }
}

// ---------------------------------------------------------------------------
// Corner Rail.ai Voice & Live Transcribe Widget
// ---------------------------------------------------------------------------
let railAiListening = false;
let railAiRec = null;
let railAiCancelPending = false;
let railAiMediaRecorder = null;
let railAiRecordedChunks = [];

function _setRailAiMicState(listening, statusText = null) {
  railAiListening = listening;
  const btn = document.getElementById('rail-ai-mic-btn');
  const icon = document.getElementById('rail-ai-mic-icon');
  const label = document.getElementById('rail-ai-mic-label');
  const pill = document.getElementById('rail-ai-status-pill');
  const wave = document.getElementById('rail-ai-waveform');

  if (wave) wave.classList.toggle('wave-active', listening);
  if (pill && statusText !== null) pill.textContent = statusText;
  if (icon) icon.textContent = listening ? '⏹️' : '🎤';
  if (label) label.textContent = listening ? 'Stop Listening' : 'Tap to Speak';
  if (btn) {
    btn.className = listening
      ? 'flex-1 py-3 px-4 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-bold text-sm flex items-center justify-center gap-2 shadow-lg shadow-rose-600/30 transition'
      : 'flex-1 py-3 px-4 rounded-xl bg-gradient-to-r from-rose-600 to-sky-600 hover:from-rose-500 hover:to-sky-500 text-white font-bold text-sm flex items-center justify-center gap-2 shadow-lg shadow-rose-600/20 transition';
  }
}

function toggleRailAiMic() {
  if (railAiListening) {
    stopRailAiVoice(false);
  } else {
    startRailAiVoice();
  }
}

function stopRailAiVoice(cancelSubmit = false) {
  railAiCancelPending = Boolean(cancelSubmit);
  if (railAiRec) {
    try {
      if (cancelSubmit && typeof railAiRec.abort === 'function') railAiRec.abort();
      else railAiRec.stop();
    } catch (e) {}
    railAiRec = null;
  }
  if (railAiMediaRecorder && railAiMediaRecorder.state !== 'inactive') {
    try { railAiMediaRecorder.stop(); } catch (e) {}
  }
  if (cancelSubmit) {
    const audioEl = document.getElementById('rail-ai-audio-player');
    if (audioEl && !audioEl.paused) audioEl.pause();
  }
  _setRailAiMicState(false, cancelSubmit ? 'Ready' : 'Processing...');
}

function startRailAiVoice() {
  if (railAiListening) return;
  if (typeof currentEntitlement !== 'undefined' && currentEntitlement && currentEntitlement.plan !== 'pro' && !currentEntitlement.ai_voice_allowed) {
    document.getElementById('rail-ai-paywall-banner')?.classList.remove('hidden');
    _setRailAiMicState(false, 'Limit Reached');
    if (typeof closeRailAiDrawer === 'function') closeRailAiDrawer();
    if (typeof openSubscriptionModal === 'function') openSubscriptionModal();
    return;
  }
  railAiCancelPending = false;

  const audioEl = document.getElementById('rail-ai-audio-player');
  if (audioEl && !audioEl.paused) audioEl.pause();
  if ('speechSynthesis' in window) window.speechSynthesis.cancel();

  const transcriptEl = document.getElementById('rail-ai-live-transcript');
  if (transcriptEl) transcriptEl.textContent = 'Listening... speak your railway question.';

  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (SpeechRec) {
    try {
      const rec = new SpeechRec();
      railAiRec = rec;
      rec.lang = APP_LANG_TO_BCP47[currentAppLang] || 'hi-IN';
      rec.interimResults = true;
      rec.continuous = false;

      let finalTranscript = '';
      let latestInterim = '';

      rec.onstart = () => {
        _setRailAiMicState(true, 'Listening live...');
      };

      rec.onresult = (event) => {
        let interim = '';
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const txt = event.results[i][0]?.transcript || '';
          if (event.results[i].isFinal) finalTranscript += `${txt} `;
          else interim += txt;
        }
        latestInterim = interim;
        const combined = `${finalTranscript}${interim}`.trim();
        if (transcriptEl && combined) {
          transcriptEl.textContent = combined;
        }
      };

      rec.onerror = (event) => {
        railAiRec = null;
        if (event.error === 'not-allowed' || event.error === 'audio-capture') {
          _setRailAiMicState(false, 'Microphone unavailable');
          if (transcriptEl) transcriptEl.textContent = 'Allow microphone access and tap "Tap to Speak".';
          return;
        }
        if (event.error === 'network' || event.error === 'service-not-allowed') {
          _startRailAiMediaFallback();
          return;
        }
        _setRailAiMicState(false, 'Ready');
      };

      rec.onend = () => {
        railAiRec = null;
        const textToSubmit = `${finalTranscript}${latestInterim}`.trim();
        if (railAiCancelPending) {
          _setRailAiMicState(false, 'Ready');
          return;
        }
        if (textToSubmit) {
          if (transcriptEl) transcriptEl.textContent = textToSubmit;
          submitRailAiTranscript(textToSubmit);
        } else {
          _setRailAiMicState(false, 'No speech heard');
        }
      };

      rec.start();
      return;
    } catch (e) {
      railAiRec = null;
    }
  }

  _startRailAiMediaFallback();
}

async function _startRailAiMediaFallback() {
  const transcriptEl = document.getElementById('rail-ai-live-transcript');
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    _setRailAiMicState(false, 'Mic unsupported');
    if (transcriptEl) transcriptEl.textContent = 'Microphone recording is not supported in this browser.';
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    railAiRecordedChunks = [];
    railAiMediaRecorder = new MediaRecorder(stream);
    railAiMediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) railAiRecordedChunks.push(e.data);
    };
    railAiMediaRecorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      if (railAiCancelPending) {
        _setRailAiMicState(false, 'Ready');
        return;
      }
      const rawMime = railAiMediaRecorder.mimeType || 'audio/webm';
      const baseMime = rawMime.split(';')[0].trim().toLowerCase() || 'audio/webm';
      const blob = new Blob(railAiRecordedChunks, { type: baseMime });
      if (blob.size > 0) {
        await sendRailAiVoiceAudio(blob, baseMime);
      } else {
        _setRailAiMicState(false, 'No audio captured');
      }
    };
    railAiMediaRecorder.start();
    _setRailAiMicState(true, 'Recording...');
    if (transcriptEl) transcriptEl.textContent = 'Listening... tap "Stop Listening" when done.';
  } catch (err) {
    _setRailAiMicState(false, 'Mic permission needed');
    if (transcriptEl) transcriptEl.textContent = 'Allow microphone permission and tap "Tap to Speak".';
  }
}

function _renderRailAiReply(data) {
  const replyBox = document.getElementById('rail-ai-reply-box');
  const replyText = document.getElementById('rail-ai-reply-text');
  const audioEl = document.getElementById('rail-ai-audio-player');
  const wave = document.getElementById('rail-ai-waveform');
  const pill = document.getElementById('rail-ai-status-pill');

  if (data.session_id) activeSessionId = data.session_id;
  if (replyBox) replyBox.classList.remove('hidden');
  if (replyText) replyText.textContent = data.reply_text || '';
  currentSpokenText = data.reply_text || '';

  if (audioEl && data.tts_status === 'success' && data.audio_base64) {
    audioEl.classList.remove('hidden');
    audioEl.src = `data:audio/${data.audio_format || 'wav'};base64,${data.audio_base64}`;
    audioEl.onplay = () => {
      if (wave) wave.classList.add('wave-active');
      if (pill) pill.textContent = 'Speaking...';
    };
    audioEl.onended = () => {
      if (wave) wave.classList.remove('wave-active');
      if (pill) pill.textContent = 'Ready';
    };
    audioEl.play().catch(() => {});
  } else if (audioEl) {
    audioEl.removeAttribute('src');
    audioEl.classList.add('hidden');
    if (pill) pill.textContent = 'Ready';
    if (data.reply_text && typeof browserFallbackSpeak === 'function') {
      browserFallbackSpeak();
    }
  }
}

async function submitRailAiTranscript(spokenText) {
  _setRailAiMicState(false, 'Thinking...');
  const replyBox = document.getElementById('rail-ai-reply-box');
  const replyText = document.getElementById('rail-ai-reply-text');
  try {
    const payload = {
      text: spokenText,
      include_audio: true,
      speaker: document.getElementById('sarvam-speaker')?.value || 'priya',
      pace: parseFloat(document.getElementById('pace-slider')?.value || '1.0'),
    };
    if (activeSessionId) payload.session_id = activeSessionId;
    const langOverride = document.getElementById('sarvam-lang')?.value || '';
    if (langOverride) payload.language_override = langOverride;

    const res = await fetch('/api/assistant/query', {
      method: 'POST',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    await refreshEntitlement();
    if (res.status === 402 || data.code === 'SUBSCRIPTION_REQUIRED') {
      document.getElementById('rail-ai-paywall-banner')?.classList.remove('hidden');
      _setRailAiMicState(false, 'Limit Reached');
      if (typeof openSubscriptionModal === 'function') openSubscriptionModal();
      return;
    }
    if (!res.ok) {
      if (replyBox) replyBox.classList.remove('hidden');
      if (replyText) replyText.textContent = data.error || 'Could not process voice command.';
      _setRailAiMicState(false, 'Ready');
      return;
    }
    _renderRailAiReply(data);
  } catch (err) {
    if (replyBox) replyBox.classList.remove('hidden');
    if (replyText) replyText.textContent = `Network error: ${err.message}`;
    _setRailAiMicState(false, 'Ready');
  }
}

async function sendRailAiVoiceAudio(audioBlob, mimeType = 'audio/webm') {
  _setRailAiMicState(false, 'Transcribing...');
  const transcriptEl = document.getElementById('rail-ai-live-transcript');
  const replyBox = document.getElementById('rail-ai-reply-box');
  const replyText = document.getElementById('rail-ai-reply-text');

  const extMap = { 'audio/webm': 'webm', 'video/webm': 'webm', 'audio/ogg': 'ogg', 'audio/mp4': 'mp4', 'audio/wav': 'wav', 'audio/mpeg': 'mp3' };
  const form = new FormData();
  form.append('file', audioBlob, `rail_ai.${extMap[mimeType] || 'webm'}`);
  form.append('include_audio', 'true');
  form.append('speaker', document.getElementById('sarvam-speaker')?.value || 'priya');
  form.append('pace', document.getElementById('pace-slider')?.value || '1.0');
  if (activeSessionId) form.append('session_id', activeSessionId);

  try {
    const res = await fetch('/api/assistant/voice', { method: 'POST', headers: getAuthHeaders(), body: form });
    const data = await res.json();
    await refreshEntitlement();
    if (res.status === 402 || data.code === 'SUBSCRIPTION_REQUIRED') {
      document.getElementById('rail-ai-paywall-banner')?.classList.remove('hidden');
      _setRailAiMicState(false, 'Limit Reached');
      if (typeof openSubscriptionModal === 'function') openSubscriptionModal();
      return;
    }
    if (!res.ok) {
      if (replyBox) replyBox.classList.remove('hidden');
      if (replyText) replyText.textContent = data.error || 'Voice transcription failed.';
      _setRailAiMicState(false, 'Ready');
      return;
    }
    if (transcriptEl && data.user_text) transcriptEl.textContent = data.user_text;
    _renderRailAiReply(data);
  } catch (err) {
    if (replyBox) replyBox.classList.remove('hidden');
    if (replyText) replyText.textContent = `Network error: ${err.message}`;
    _setRailAiMicState(false, 'Ready');
  }
}
