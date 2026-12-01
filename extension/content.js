(() => {
  if (document.getElementById("studio-voice-bar")) return;

  const HOST = window.location.hostname;

  const SITE_SELECTORS = {
    "aistudio.google.com":
      'ms-chat-turn .chat-turn-container.model, ms-chat-turn [data-turn-role="model"], ms-chat-turn .model-prompt-container',
    "claude.ai": '.font-claude-response, .font-claude-message, [data-testid="assistant-message"]',
    "chatgpt.com": '[data-message-author-role="assistant"]',
    "gemini.google.com": "model-response, .model-response-text",
    "www.perplexity.ai": ".prose",
  };

  const TURN_SELECTOR =
    SITE_SELECTORS[HOST] ||
    'ms-chat-turn .chat-turn-container.model, [data-message-author-role="assistant"], .font-claude-message';

  const EXCLUDE_ANCESTOR = [
    "pre",
    "code",
    "ms-code-block",
    ".code-block-decoration",
    "ms-thought-chunk",
    ".thought-container",
    "mat-expansion-panel",
    "details",
    "button",
    "nav",
    "footer",
    ".turn-footer",
    "ms-chat-turn-options",
    ".disclaimer",
    ".sv-msg-controls",
  ].join(", ");

  const INLINE_STRIP = "pre, code, button, mat-icon, svg, script, style, .sv-msg-controls";
  const SPEEDS = [0.9, 1.0, 1.15, 1.3];

  let siteEnabled = true;
  let autoRead = true;
  let collapsed = false;
  let voice = "";
  let speed = 1.0;
  let playing = false;
  let paused = false;
  let lastSpoken = "";
  let settleTimer = null;
  let healthTimer = null;
  let observer = null;
  let invalidated = false;
  let isMutating = false;

  function teardown() {
    invalidated = true;
    if (healthTimer) window.clearInterval(healthTimer);
    if (settleTimer) window.clearTimeout(settleTimer);
    if (observer) observer.disconnect();
  }

  function safeSend(msg, cb) {
    if (invalidated || !chrome?.runtime?.id) {
      teardown();
      return;
    }
    try {
      chrome.runtime.sendMessage(msg, (res) => {
        if (chrome.runtime.lastError) {
          if (/invalidated/i.test(chrome.runtime.lastError.message || "")) teardown();
          cb?.(null);
          return;
        }
        cb?.(res);
      });
    } catch {
      teardown();
    }
  }

  function safeStorageSet(obj) {
    if (invalidated || !chrome?.runtime?.id) return;
    try {
      chrome.storage.local.set(obj);
    } catch {
      teardown();
    }
  }

  /**
   * Allowlist prose extractor: only reads real paragraphs, headings, and list
   * items that are NOT inside code blocks, thinking panels, or UI chrome.
   */
  function extractCleanText(el) {
    if (!el) return "";
    try {
      const blocks = Array.from(el.querySelectorAll("p, li, h1, h2, h3, h4, blockquote"));
      const kept = blocks.filter((node) => {
        if (node.closest(EXCLUDE_ANCESTOR)) return false;
        // Avoid double-reading a <p> nested inside an <li> or <blockquote> already kept
        return !blocks.some((other) => other !== node && other.contains(node) && !other.closest(EXCLUDE_ANCESTOR));
      });

      const pieces = [];
      for (const node of kept) {
        const clone = node.cloneNode(true);
        clone.querySelectorAll(INLINE_STRIP).forEach((n) => n.remove());
        const txt = (clone.innerText || clone.textContent || "").replace(/\s+/g, " ").trim();
        if (!txt) continue;
        // Skip Google disclaimer boilerplate
        if (/^google ai models may make mistakes/i.test(txt)) continue;
        pieces.push(/[.!?]$/.test(txt) ? txt : `${txt}.`);
      }
      return pieces.join(" ").trim();
    } catch {
      return "";
    }
  }

  function getTurns() {
    try {
      const raw = Array.from(document.querySelectorAll(TURN_SELECTOR));
      return raw.filter((el) => !raw.some((other) => other !== el && other.contains(el)));
    } catch {
      return [];
    }
  }

  function getLatestReply() {
    const turns = getTurns();
    if (!turns.length) return "";
    return extractCleanText(turns[turns.length - 1]);
  }

  function speak(text) {
    if (!text) return;
    playing = true;
    paused = false;
    renderState();
    safeSend({ type: "SPEAK", text, voice, speed });
  }

  function stop() {
    playing = false;
    paused = false;
    renderState();
    safeSend({ type: "STOP" });
  }

  function togglePause() {
    safeSend({ type: "PAUSE" }, (res) => {
      if (res && res.ok) {
        paused = Boolean(res.paused);
        renderState();
      }
    });
  }

  function readNow() {
    const selected = window.getSelection()?.toString().trim();
    const text = selected || getLatestReply();
    if (!text) return;
    if (!selected) lastSpoken = text;
    speak(text);
  }

  function attachMessageButtons() {
    if (!siteEnabled || invalidated) return;
    isMutating = true;
    try {
      for (const turn of getTurns()) {
        if (turn.getAttribute("data-sv-attached") === "1") continue;
        if (turn.querySelector(".sv-msg-controls")) {
          turn.setAttribute("data-sv-attached", "1");
          continue;
        }
        const text = extractCleanText(turn);
        if (text.length < 6) continue;
        turn.setAttribute("data-sv-attached", "1");

        const wrap = document.createElement("div");
        wrap.className = "sv-msg-controls";
        wrap.style.cssText = "display:flex;gap:6px;margin-top:6px;align-items:center;";

        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = "Listen (offline)";
        btn.style.cssText = [
          "background:rgba(10,186,181,0.12)",
          "color:#2dd4bf",
          "border:1px solid rgba(10,186,181,0.35)",
          "border-radius:999px",
          "padding:3px 9px",
          "cursor:pointer",
          "font:500 11px/1.2 ui-monospace, SFMono-Regular, Menlo, monospace",
        ].join(";");
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          const fresh = extractCleanText(turn);
          if (fresh) speak(fresh);
        });

        wrap.appendChild(btn);
        turn.appendChild(wrap);
      }
    } catch {
      /* ignore transient DOM mutations */
    } finally {
      isMutating = false;
    }
  }

  const bar = document.createElement("div");
  bar.id = "studio-voice-bar";
  bar.style.cssText = [
    "position:fixed",
    "right:18px",
    "bottom:72px",
    "z-index:2147483647",
    "display:flex",
    "align-items:center",
    "gap:6px",
    "padding:6px 10px",
    "border-radius:999px",
    "background:#0b0b0c",
    "color:#eceae4",
    "border:1px solid rgba(10,186,181,0.45)",
    "box-shadow:0 8px 24px rgba(0,0,0,0.45)",
    "font:500 12px/1 ui-monospace, SFMono-Regular, Menlo, monospace",
    "user-select:none",
  ].join(";");

  const grip = document.createElement("span");
  grip.title = "Drag to move Studio Voice";
  grip.style.cssText =
    "display:inline-flex;align-items:center;gap:6px;cursor:grab;padding:2px 2px;";

  const dot = document.createElement("span");
  dot.style.cssText =
    "width:8px;height:8px;border-radius:50%;background:#6a6761;display:inline-block;transition:box-shadow 0.2s;";
  grip.appendChild(dot);

  function makeBtn(label) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    b.style.cssText = [
      "background:#1c1c1f",
      "color:#eceae4",
      "border:1px solid rgba(236,234,228,0.14)",
      "border-radius:999px",
      "padding:5px 9px",
      "cursor:pointer",
      "font:inherit",
    ].join(";");
    return b;
  }

  const controls = document.createElement("div");
  controls.style.cssText = "display:flex;align-items:center;gap:6px;";

  const autoBtn = makeBtn("Auto: ON");
  const readBtn = makeBtn("Read");
  const pauseBtn = makeBtn("Pause");
  const stopBtn = makeBtn("Stop");
  const speedBtn = makeBtn("1.0x");
  const toggleBtn = makeBtn("–");
  toggleBtn.title = "Collapse or expand Studio Voice bar";

  const voiceSel = document.createElement("select");
  voiceSel.title = "Switch offline voice";
  voiceSel.style.cssText = [
    "background:#1c1c1f",
    "color:#eceae4",
    "border:1px solid rgba(236,234,228,0.14)",
    "border-radius:999px",
    "padding:4px 8px",
    "max-width:118px",
    "font:inherit",
    "cursor:pointer",
  ].join(";");

  function renderAuto() {
    autoBtn.textContent = autoRead ? "Auto: ON" : "Auto: OFF";
    autoBtn.style.borderColor = autoRead ? "#0ABAB5" : "rgba(236,234,228,0.14)";
    autoBtn.style.color = autoRead ? "#2dd4bf" : "#8e8b84";
  }

  function renderState() {
    pauseBtn.textContent = paused ? "Resume" : "Pause";
    pauseBtn.style.borderColor = paused ? "#f0b055" : "rgba(236,234,228,0.14)";
    pauseBtn.style.color = paused ? "#f0b055" : "#eceae4";
    if (playing && !paused) {
      dot.style.boxShadow = "0 0 0 4px rgba(10,186,181,0.35)";
    } else if (paused) {
      dot.style.boxShadow = "0 0 0 4px rgba(240,176,85,0.3)";
    } else {
      dot.style.boxShadow = "none";
    }
  }

  function renderSpeed() {
    speedBtn.textContent = `${speed.toFixed(2).replace(/0$/, "")}x`;
  }

  function renderCollapsed() {
    controls.style.display = collapsed ? "none" : "flex";
    toggleBtn.textContent = collapsed ? "SV" : "–";
  }

  function applyVisibility() {
    bar.style.display = siteEnabled ? "flex" : "none";
    document.querySelectorAll(".sv-msg-controls").forEach((n) => {
      n.style.display = siteEnabled ? "flex" : "none";
    });
  }

  let dragOffset = null;
  grip.addEventListener("pointerdown", (e) => {
    const rect = bar.getBoundingClientRect();
    dragOffset = { dx: e.clientX - rect.left, dy: e.clientY - rect.top };
    grip.style.cursor = "grabbing";
    grip.setPointerCapture(e.pointerId);
  });
  grip.addEventListener("pointermove", (e) => {
    if (!dragOffset) return;
    const x = Math.max(8, Math.min(window.innerWidth - bar.offsetWidth - 8, e.clientX - dragOffset.dx));
    const y = Math.max(8, Math.min(window.innerHeight - bar.offsetHeight - 8, e.clientY - dragOffset.dy));
    bar.style.left = `${x}px`;
    bar.style.top = `${y}px`;
    bar.style.right = "auto";
    bar.style.bottom = "auto";
  });
  grip.addEventListener("pointerup", () => {
    dragOffset = null;
    grip.style.cursor = "grab";
  });

  autoBtn.addEventListener("click", () => {
    autoRead = !autoRead;
    safeStorageSet({ autoRead });
    renderAuto();
  });
  readBtn.addEventListener("click", readNow);
  pauseBtn.addEventListener("click", togglePause);
  stopBtn.addEventListener("click", stop);
  speedBtn.addEventListener("click", () => {
    const idx = SPEEDS.findIndex((s) => Math.abs(s - speed) < 0.02);
    speed = SPEEDS[(idx + 1) % SPEEDS.length];
    safeStorageSet({ speed });
    renderSpeed();
  });
  voiceSel.addEventListener("change", () => {
    voice = voiceSel.value;
    safeStorageSet({ voice });
  });
  toggleBtn.addEventListener("click", () => {
    collapsed = !collapsed;
    safeStorageSet({ collapsed });
    renderCollapsed();
  });

  controls.append(autoBtn, readBtn, pauseBtn, stopBtn, speedBtn, voiceSel);
  bar.append(grip, controls, toggleBtn);
  document.body.appendChild(bar);

  function syncVoices(voices, activeVoice) {
    const key = voices.join("|");
    if (voiceSel.getAttribute("data-loaded") === key) {
      if (voice) voiceSel.value = voice;
      return;
    }
    voiceSel.setAttribute("data-loaded", key);
    voiceSel.replaceChildren();
    if (!voices.length) {
      voiceSel.style.display = "none";
      return;
    }
    voiceSel.style.display = "inline-block";
    voices.forEach((v) => {
      const opt = document.createElement("option");
      opt.value = v;
      opt.textContent = v.replace(/^en_US-/, "").replace(/^en_GB-/, "").replace(/-(high|medium|low)$/, "");
      voiceSel.appendChild(opt);
    });
    const chosen = voice && voices.includes(voice) ? voice : activeVoice || voices[0];
    voice = chosen;
    voiceSel.value = chosen;
  }

  function checkHealth() {
    safeSend({ type: "HEALTH" }, (res) => {
      if (res && res.ok) {
        dot.style.background = "#0ABAB5";
        bar.title = `Studio Voice ON_DEVICE (${res.engine})`;
        syncVoices(res.voices || [], res.voice || "");
        playing = Boolean(res.playing);
        paused = Boolean(res.paused);
        renderState();
      } else if (!invalidated) {
        dot.style.background = "#ff7a70";
        dot.style.boxShadow = "none";
        bar.title = "Run ~/studio-voice/start.sh to enable offline voice";
      }
    });
  }

  try {
    chrome.storage.local.get(
      { autoRead: true, collapsed: false, voice: "", speed: 1.0, sites: {} },
      (res) => {
        if (invalidated || chrome.runtime.lastError) return;
        autoRead = Boolean(res.autoRead);
        collapsed = Boolean(res.collapsed);
        voice = res.voice || "";
        speed = Number(res.speed) || 1.0;
        const sites = res.sites || {};
        siteEnabled = sites[HOST] !== false;
        lastSpoken = getLatestReply();
        renderAuto();
        renderSpeed();
        renderCollapsed();
        renderState();
        applyVisibility();
        attachMessageButtons();
        checkHealth();
      },
    );

    chrome.storage.onChanged.addListener((changes) => {
      if (invalidated) return;
      if (changes.sites) {
        const next = changes.sites.newValue || {};
        siteEnabled = next[HOST] !== false;
        applyVisibility();
        if (siteEnabled) attachMessageButtons();
      }
      if (changes.voice) {
        voice = changes.voice.newValue || "";
        if (voice) voiceSel.value = voice;
      }
      if (changes.speed) {
        speed = Number(changes.speed.newValue) || 1.0;
        renderSpeed();
      }
    });
  } catch {
    teardown();
  }

  healthTimer = window.setInterval(checkHealth, 5000);

  observer = new MutationObserver(() => {
    if (isMutating || !siteEnabled || invalidated) return;
    attachMessageButtons();
    if (!autoRead) return;
    window.clearTimeout(settleTimer);
    settleTimer = window.setTimeout(() => {
      if (invalidated) return;
      const latest = getLatestReply();
      if (latest && latest.length > 5 && latest !== lastSpoken) {
        lastSpoken = latest;
        speak(latest);
      }
    }, 1800);
  });
  observer.observe(document.body, { childList: true, subtree: true, characterData: true });

  window.addEventListener("keydown", (e) => {
    if (!siteEnabled || invalidated) return;
    if (e.altKey && e.key.toLowerCase() === "r") {
      e.preventDefault();
      readNow();
    } else if (e.altKey && e.key.toLowerCase() === "p") {
      e.preventDefault();
      togglePause();
    } else if (e.altKey && e.key.toLowerCase() === "s") {
      e.preventDefault();
      stop();
    }
  });
})();
