const SITES = [
  ["aistudio.google.com", "Google AI Studio"],
  ["claude.ai", "Claude (offline voice)"],
  ["chatgpt.com", "ChatGPT"],
  ["gemini.google.com", "Gemini Web"],
  ["www.perplexity.ai", "Perplexity"],
];

const DEFAULT_SITES = Object.fromEntries(SITES.map(([host]) => [host, true]));

const statusEl = document.getElementById("status");
const engineEl = document.getElementById("engine");
const voiceEl = document.getElementById("voice");
const sitesEl = document.getElementById("sites");
const whoEl = document.getElementById("who");
const readCardBtn = document.getElementById("read-card");
const cardStatusEl = document.getElementById("card-status");

chrome.storage.local.get({ sites: DEFAULT_SITES, voice: "", awarenisticWho: "" }, (stored) => {
  if (chrome.runtime.lastError) return;
  const siteState = { ...DEFAULT_SITES, ...(stored.sites || {}) };
  if (stored.awarenisticWho) whoEl.value = stored.awarenisticWho;

  SITES.forEach(([host, label]) => {
    const row = document.createElement("label");
    row.className = "row";
    const span = document.createElement("span");
    span.textContent = label;
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = Boolean(siteState[host]);
    cb.addEventListener("change", () => {
      siteState[host] = cb.checked;
      chrome.storage.local.set({ sites: siteState });
    });
    row.append(span, cb);
    sitesEl.appendChild(row);
  });

  chrome.runtime.sendMessage({ type: "HEALTH" }, (res) => {
    if (chrome.runtime.lastError || !res || !res.ok) {
      statusEl.textContent = "SERVER OFF";
      statusEl.className = "pill off";
      engineEl.textContent = "Run ~/studio-voice/start.sh";
      return;
    }
    statusEl.textContent = "ON_DEVICE";
    statusEl.className = "pill";
    engineEl.textContent = res.engine || "connected";
    const voices = res.voices || [];
    voiceEl.replaceChildren();
    if (voices.length === 0) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = res.engine || "Default voice";
      voiceEl.appendChild(opt);
    } else {
      voices.forEach((v) => {
        const opt = document.createElement("option");
        opt.value = v;
        opt.textContent = v;
        if (v === (stored.voice || res.voice)) opt.selected = true;
        voiceEl.appendChild(opt);
      });
    }
  });
});

voiceEl.addEventListener("change", () => {
  chrome.storage.local.set({ voice: voiceEl.value });
});

whoEl.addEventListener("change", () => {
  chrome.storage.local.set({ awarenisticWho: whoEl.value.trim() });
});

readCardBtn.addEventListener("click", () => {
  const who = whoEl.value.trim();
  if (!who) {
    cardStatusEl.textContent = "Enter a sender name, phone, or email first.";
    return;
  }
  chrome.storage.local.set({ awarenisticWho: who });
  cardStatusEl.textContent = "Reading card from 127.0.0.1:3600…";
  chrome.runtime.sendMessage({ type: "AWARENISTIC_CASE", who, voice: voiceEl.value }, (res) => {
    if (chrome.runtime.lastError || !res || !res.ok) {
      cardStatusEl.textContent = "Awarenistic offline or case not found.";
      return;
    }
    cardStatusEl.textContent = res.spokenText ? "Speaking card offline." : "Card has nothing to read.";
  });
});
