#!/bin/bash
# Builds every file. When a source is down, that file keeps its last good version, whose own time tells the app how old it is.
set -u
mkdir -p site last
git fetch -q --depth 1 origin data || { echo 'The last files cannot be read, so nothing is replaced this hour.'; exit 1; }
git archive FETCH_HEAD | tar -x -C last
make() { # name, minutes, command...
  local f=$1 m=$2; shift 2
  for try in 1 2; do
    if timeout "${m}m" "$@"; then return 0; fi
    echo "::warning::$f failed (try $try)"; sleep 15
  done
  rm -rf "site/$f"; [ -e "last/$f" ] && cp -r "last/$f" "site/$f"
}
make fires.json 5 python feed/build_feed.py site/fires.json
make aqi.json 4 python feed/build_aqi.py site/aqi.json
make forecast.json 4 python feed/build_forecast.py site/forecast.json
make field.json 5 python feed/build_field.py site/field.json
make fine 12 python feed/build_fine.py site/fine last/fine      # farm weather, one file per degree
make seasons.json 5 python feed/build_history.py history site/seasons.json
[ -s site/fires.json ]
