#!/usr/bin/env bash
# Validates the data model with nac-validate against the official schema and rules of the
# pinned netascode/nac-meraki module, plus this repo's rules/.
#
#   scripts/validate.sh                  validate data/ and data/sites/
#   scripts/validate.sh extra.nac.yaml   also include a candidate site file (agent pre-check)
#
# Needs: python3 with nac-validate (pip install -r requirements.txt), curl.
# Exit codes are nac-validate's: 0 ok, 1 rule violation, 2 syntax/schema error, 3 config error.
set -euo pipefail
cd "$(dirname "$0")/.."

MODULE_VERSION="${NAC_MODULE_VERSION:-$(sed -n 's/^ *version *= *"\([0-9.]*\)".*/\1/p' main.tf | head -1)}"
CACHE=".nac/v${MODULE_VERSION}"
BASE="https://raw.githubusercontent.com/netascode/terraform-meraki-nac-meraki/v${MODULE_VERSION}/nac"

if [ ! -f "$CACHE/schema.yaml" ]; then
  mkdir -p "$CACHE/rules"
  curl -fsSL "$BASE/schema.yaml" -o "$CACHE/schema.yaml"
  # Official semantic rules shipped with the module (listed in its GitHub tree).
  for rule in $(curl -fsSL "https://api.github.com/repos/netascode/terraform-meraki-nac-meraki/contents/nac/rules?ref=v${MODULE_VERSION}" \
                | python3 -c 'import json,sys; print(" ".join(x["name"] for x in json.load(sys.stdin) if x["name"].endswith(".py")))'); do
    curl -fsSL "$BASE/rules/$rule" -o "$CACHE/rules/$rule"
  done
fi

# !env values only need to exist for validation; real values are used by Terraform.
export MERAKI_ORG_NAME="${MERAKI_ORG_NAME:-validation-org}"
export NAC_CORPORATE_PSK="${NAC_CORPORATE_PSK:-validation-only-psk}"

# Validate the merged model: everything in data/, data/sites/ and any extra files given.
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cp data/*.nac.yaml "$WORK"/
for f in data/sites/*.nac.yaml; do
  [ -e "$f" ] || continue
  cp "$f" "$WORK/site-$(basename "$f")"
done
# A candidate replaces the committed file of the same site, so updates don't count twice.
for f in "$@"; do cp "$f" "$WORK/site-$(basename "$f")"; done

echo "nac-validate $(nac-validate --version 2>/dev/null | tail -1) | schema: netascode/nac-meraki v${MODULE_VERSION}"
nac-validate "$WORK" -s "$CACHE/schema.yaml" -r "$CACHE/rules" -r rules
