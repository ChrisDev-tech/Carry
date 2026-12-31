#!/bin/bash
set -euo pipefail
[[ $# == 5 && $1 == --carry ]] || exit 64
: "${STRATA_API_KEY:?Carry-sessiesleutel ontbreekt}"
cd -- "$(dirname -- "$0")/.."
export LD_LIBRARY_PATH="$PWD/cuda/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec env/bin/python -IB nemochonk-pr10138/serve-autofit.py "${@:2}"
