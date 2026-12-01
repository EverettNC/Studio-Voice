#!/bin/sh
set -eu
DIR="$(CDPATH= cd "$(dirname "$0")" && pwd)"
URL="http://127.0.0.1:${STUDIO_VOICE_PORT:-7470}/health"
PIDFILE="/tmp/studio-voice.pid"
LOG="/tmp/studio-voice.log"
PY="$DIR/.venv/bin/python"
[ -x "$PY" ] || PY="python3"

stop_all() {
  if [ -f "$PIDFILE" ]; then
    OLD_PID="$(cat "$PIDFILE" 2>/dev/null || true)"
    [ -n "$OLD_PID" ] && kill "$OLD_PID" 2>/dev/null || true
    rm -f "$PIDFILE"
  fi
  pkill -f "studio-voice/server.py" 2>/dev/null || true
  pkill -f "server.py" 2>/dev/null || true
  sleep 0.3
}

case "${1:-bg}" in
  stop)
    stop_all
    echo "Studio Voice stopped."
    exit 0
    ;;
  status)
    if curl -sf --max-time 2 "$URL"; then
      echo ""
      exit 0
    fi
    echo "Studio Voice is not running."
    exit 1
    ;;
  fg)
    stop_all
    exec "$PY" "$DIR/server.py"
    ;;
  bg|start)
    if curl -sf -o /dev/null --max-time 2 "$URL"; then
      echo "Studio Voice already running on $URL"
      exit 0
    fi
    nohup "$PY" "$DIR/server.py" >>"$LOG" 2>&1 &
    echo "$!" > "$PIDFILE"
    i=0
    while [ "$i" -lt 15 ]; do
      if curl -sf --max-time 2 "$URL"; then
        echo ""
        exit 0
      fi
      i=$((i + 1))
      sleep 1
    done
    echo "Studio Voice failed to start. Last lines of $LOG:"
    tail -n 20 "$LOG"
    exit 1
    ;;
  *)
    echo "Usage: ./start.sh [start|bg|fg|stop|status]"
    exit 2
    ;;
esac
