#!/bin/bash
# Double-click to open the Neon Light Repository viewer (needs Python 3, built into macOS dev tools).
cd "$(dirname "$0")"
PORT=8765
( sleep 1; open "http://localhost:$PORT/" ) &
echo "Serving the viewer at http://localhost:$PORT  — close this window to stop."
python3 -m http.server $PORT
