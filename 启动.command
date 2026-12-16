#!/bin/zsh
cd "${0:A:h}" || exit 1
if curl -fsS http://127.0.0.1:18762/ 2>/dev/null | grep -q 'BioDesk'; then
  open http://127.0.0.1:18762/
elif [[ -x .venv/bin/python ]]; then
  exec .venv/bin/python server.py
elif [[ -x "${BIODESK_TOOLS:-.tools}/bio/bin/python" ]]; then
  exec "${BIODESK_TOOLS:-.tools}/bio/bin/python" server.py
else
  exec python3 server.py
fi
