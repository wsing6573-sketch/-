#!/bin/bash
cd "$(dirname "$0")"
python3 build_dashboard.py
open "http://127.0.0.1:8765/"
python3 serve_dashboard.py --port 8765
