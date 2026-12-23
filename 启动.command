#!/bin/zsh
cd "${0:A:h}" || exit 1
# The default launcher always requests a private project handoff from desk_hub.
# Retain the older isolated server mode only for an explicitly selected port.
ports=()
if [[ -n "$BIODESK_PORT" ]]; then ports=("$BIODESK_PORT"); fi
for port in "${ports[@]}"; do
  [[ "$port" == <1-65535> ]] || exit 1
  address="http://127.0.0.1:$port/"
  page=$(curl --noproxy '*' -fsS --max-time 2 "$address" 2>/dev/null)
  if [[ "$page" == *'id="operationPane"'* && "$page" == *'BioDesk'* ]]; then
    open "$address"
    exit $?
  fi
  if [[ -z "$BIODESK_PORT" && "$port" == 18762 && "$page" == *'BioDesk'* ]]; then
    export BIODESK_PORT=18763
  fi
done
if [[ -x .venv/bin/python ]]; then
  exec .venv/bin/python server.py
elif [[ -x "${BIODESK_TOOLS:-.tools}/bio/bin/python" ]]; then
  exec "${BIODESK_TOOLS:-.tools}/bio/bin/python" server.py
else
  exec python3 server.py
fi
