#!/bin/sh
set -eu
DIR="$(CDPATH= cd "$(dirname "$0")" && pwd)"
VENV_PY="$DIR/.venv/bin/python"

if [ ! -x "$VENV_PY" ]; then
  echo "Run ./install.sh first."
  exit 1
fi

case "${1:-list}" in
  list)
    echo "Installed offline voices:"
    ls -1 "$DIR/voices"/*.onnx 2>/dev/null | sed 's#.*/##; s/\.onnx$//' || echo "  (none yet)"
    echo ""
    echo "Popular Piper voices you can add with ./voices.sh add <name>:"
    echo "  en_US-ryan-high        (US male, crisp)"
    echo "  en_US-amy-medium       (US female, warm)"
    echo "  en_US-lessac-medium    (US female, neutral)"
    echo "  en_GB-alan-medium      (UK male)"
    echo "  en_GB-alba-medium      (Scottish female)"
    ;;
  add)
    VOICE="${2:-}"
    [ -n "$VOICE" ] || { echo "Usage: ./voices.sh add <voice_name>"; exit 2; }
    CERT_PATH="$("$VENV_PY" -c 'import certifi; print(certifi.where())')"
    cd "$DIR/voices"
    SSL_CERT_FILE="$CERT_PATH" "$VENV_PY" -m piper.download_voices "$VOICE"
    echo "Installed $VOICE — it is now available in the Studio Voice picker."
    ;;
  *)
    echo "Usage: ./voices.sh [list|add <voice_name>]"
    exit 2
    ;;
esac
