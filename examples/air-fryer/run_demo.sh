#!/bin/sh
set -eu
demo_dir=${1:-/tmp/golden-air-fryer}
fixture_dir=$(CDPATH= cd -- "$(dirname -- "$0")/fixtures" && pwd)
mkdir -p "$demo_dir"
python3 -m golden -C "$demo_dir" init --title "Choose a new air fryer"
python3 -m golden -C "$demo_dir" decision import "$fixture_dir/decision.json"
python3 -m golden -C "$demo_dir" criterion import "$fixture_dir/criteria.json"
python3 -m golden -C "$demo_dir" option import "$fixture_dir/options.json"
python3 -m golden -C "$demo_dir" constraint import "$fixture_dir/constraints.json"
python3 -m golden -C "$demo_dir" preference set "$fixture_dir/preferences.json"
python3 -m golden -C "$demo_dir" research ingest --bundle "$fixture_dir/evidence.json"
python3 -m golden -C "$demo_dir" analyze
python3 -m golden -C "$demo_dir" viz explore --output-dir "$demo_dir/reports/explorer"
python3 -m golden -C "$demo_dir" report build --output-dir "$demo_dir/reports"
python3 -m golden -C "$demo_dir" next
