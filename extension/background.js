const BASE = "http://127.0.0.1:7470";

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  (async () => {
    try {
      if (msg.type === "HEALTH") {
        const res = await fetch(`${BASE}/health`);
        sendResponse(await res.json());
      } else if (msg.type === "VOICES") {
        const res = await fetch(`${BASE}/voices`);
        sendResponse(await res.json());
      } else if (msg.type === "SPEAK") {
        const res = await fetch(`${BASE}/speak`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text: msg.text || "",
            voice: msg.voice || undefined,
            speed: msg.speed || undefined,
          }),
        });
        sendResponse(await res.json());
      } else if (msg.type === "PAUSE") {
        const res = await fetch(`${BASE}/pause`, { method: "POST" });
        sendResponse(await res.json());
      } else if (msg.type === "STOP") {
        const res = await fetch(`${BASE}/stop`, { method: "POST" });
        sendResponse(await res.json());
      }
    } catch (err) {
      sendResponse({ ok: false, error: String(err) });
    }
  })();
  return true;
});
