#!/bin/bash
cd "$(dirname "$0")" || exit 1
python3 app/start.py
read -r -p "Press Enter to close."
