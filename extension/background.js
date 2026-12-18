const BASE = "http://127.0.0.1:7470";
const AWARENISTIC_BASE = "http://127.0.0.1:3600";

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
      } else if (msg.type === "AWARENISTIC_HEALTH") {
        const res = await fetch(`${AWARENISTIC_BASE}/health`);
        sendResponse(await res.json());
      } else if (msg.type === "AWARENISTIC_CASE") {
        const who = encodeURIComponent((msg.who || "").trim());
        const res = await fetch(`${AWARENISTIC_BASE}/case/${who}`);
        const data = await res.json();
        const card = data.card || {};
        const lines = [
          card.heading || "",
          ...(card.saw || []),
          ...(card.means || []),
          ...(card.do_now || []),
        ].filter(Boolean);
        const spokenText = lines.join(". ");
        if (spokenText) {
          await fetch(`${BASE}/speak`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              text: spokenText,
              voice: msg.voice || undefined,
              speed: msg.speed || undefined,
            }),
          });
        }
        sendResponse({ ok: res.ok, data, spokenText });
      }
    } catch (err) {
      sendResponse({ ok: false, error: String(err) });
    }
  })();
  return true;
});
