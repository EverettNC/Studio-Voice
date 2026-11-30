# Studio Voice

100% offline neural voice readback for AI developer studios — built so
neurodivergent engineers (autism, ADHD, dyslexia, visual fatigue) are never
locked out behind silent walls of text, and voice audio never leaves your
machine.

`EXECUTION_LOCALITY: ON_DEVICE · LEFT_MACHINE: FALSE`

## Why this exists

Developer tools like Google AI Studio still ship without native voice readback,
and cloud voice features in AI chat apps route your responses through remote
servers. **Studio Voice** fixes both locally: a lightweight Python neural voice
server bound strictly to `127.0.0.1:7470` paired with a Manifest V3 browser
extension that stays Trusted-Types clean and skips code blocks automatically.

## Features

- **Gapless local neural speech** via [Piper](https://github.com/OHF-Voice/piper1-gpl)
  — pre-buffers the next sentence while the current one plays
- **True pause and resume** mid-sentence plus instant stop
- **Skips code blocks & thinking panels** so you hear clean prose, not raw code
- **Multi-studio support with per-site toggles** — Google AI Studio, Claude
  (100% offline instead of cloud voice), ChatGPT, Gemini Web, and Perplexity
- **Per-message `Listen (offline)` buttons** on every reply
- **Draggable, collapsible floating bar** with Auto-Read, Read, Pause, Stop,
  Speed (`0.9x`–`1.3x`), and live Voice switcher
- **Keyboard shortcuts:** `Alt+R` read selection or last reply · `Alt+P` pause
  or resume · `Alt+S` stop immediately
- **Pluggable voice hook:** set `VOICE_CMD` to pipe text into your own local
  voice engine (e.g. `christman_sound_clean`)
- **Zero cloud, zero API keys, zero telemetry** — macOS and Linux

## Quick start

~~~bash
git clone https://github.com/EverettNC/Studio-Voice.git
cd Studio-Voice
./install.sh
./start.sh
~~~

Load the Chrome / Brave / Arc / Edge extension:

1. Open `chrome://extensions`
2. Enable **Developer mode**
3. Click **Load unpacked** and select the `extension/` folder
4. Refresh your AI Studio or Claude tab

## Commands

~~~bash
./start.sh                  # start in background (idempotent)
./start.sh status           # check health & active voice
./start.sh stop             # stop server
./voices.sh list            # list installed & recommended offline voices
./voices.sh add en_GB-alan-medium
./install-autostart.sh      # macOS LaunchAgent: auto-start on login
./uninstall-autostart.sh    # remove macOS LaunchAgent
~~~

## Tests

~~~bash
python3 -m unittest discover -p 'test_*.py' -v
~~~

## License

Apache 2.0 — The Christman AI Project and Robotics Division, Inc.
