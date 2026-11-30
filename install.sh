#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p voices

python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install "piper-tts>=1.3.0" certifi

CERT_PATH="$(.venv/bin/python -c 'import certifi; print(certifi.where())')"
cd voices
SSL_CERT_FILE="$CERT_PATH" ../.venv/bin/python -m piper.download_voices en_US-ryan-high
SSL_CERT_FILE="$CERT_PATH" ../.venv/bin/python -m piper.download_voices en_US-amy-medium

echo ""
echo "Studio Voice installed cleanly (100% offline voices: ryan, amy)."
echo "Next: ./start.sh  then load ~/studio-voice/extension in chrome://extensions"
