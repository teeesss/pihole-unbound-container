#!/bin/bash
# Bash-level unit tests for update-checker security parsing, downgrade guard, and tag filtering
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

# Source the exact production library used by .github/workflows/update-checker.yml
# shellcheck source=../../.github/scripts/update_lib.sh
source "$PROJECT_ROOT/.github/scripts/update_lib.sh"

PASS_COUNT=0
FAIL_COUNT=0

assert_eq() {
  local expected="$1"
  local actual="$2"
  local msg="$3"
  if [ "$expected" = "$actual" ]; then
    echo "  [PASS] $msg"
    PASS_COUNT=$(( PASS_COUNT + 1 ))
  else
    echo "  [FAIL] $msg (Expected '$expected', got '$actual')"
    FAIL_COUNT=$(( FAIL_COUNT + 1 ))
  fi
}

echo "Running update-checker bash unit tests (production update_lib.sh)..."

# Test 1: CVE pattern detection
if is_security_release "Fix CVE-2026-35501 island trust anchor bypass"; then
  assert_eq "0" "0" "CVE-2026-35501 identified as security release"
else
  assert_eq "0" "1" "CVE-2026-35501 identified as security release"
fi

REASON=$(extract_security_reason "Fix CVE-2026-35501 island trust anchor bypass")
assert_eq "CVE detected: CVE-2026-35501" "$REASON" "CVE extraction formatted correctly"

# Test 2: High severity keywords (space, hyphen, and multi-line)
if is_security_release "High severity memory corruption in resolver"; then
  assert_eq "0" "0" "High severity keyword identified"
else
  assert_eq "0" "1" "High severity keyword identified"
fi

if is_security_release "Fix remote-code-execution bug"; then
  assert_eq "0" "0" "Hyphenated remote-code-execution identified"
else
  assert_eq "0" "1" "Hyphenated remote-code-execution identified"
fi

MULTILINE_RCE=$(printf "Fix remote\ncode execution in parser")
if is_security_release "$MULTILINE_RCE"; then
  assert_eq "0" "0" "Multi-line wrapped remote code execution identified"
else
  assert_eq "0" "1" "Multi-line wrapped remote code execution identified"
fi

# Test 3: Standard clean release
if is_security_release "feat: add dark mode and translation updates"; then
  assert_eq "0" "1" "Standard release not flagged as security"
else
  assert_eq "0" "0" "Standard release not flagged as security"
fi

# Test 4: Threshold calculations
SEC_THRESH=$(get_threshold_seconds "Fix CVE-2026-35501" 0 false)
assert_eq "43200" "$SEC_THRESH" "Security release gets 12h (43200s)"

STD_THRESH=$(get_threshold_seconds "feat: normal update" 0 false)
assert_eq "86400" "$STD_THRESH" "Standard release gets 24h (86400s)"

OVR_THRESH=$(get_threshold_seconds "feat: normal update" 6 false)
assert_eq "21600" "$OVR_THRESH" "Manual override 6h respected (21600s)"

FORCE_THRESH=$(get_threshold_seconds "Fix CVE-2026-35501" 0 true)
assert_eq "0" "$FORCE_THRESH" "Force immediate sets threshold to 0s"

# Test 5: Real-world Unbound 1.26.2 payload
UNBOUND_PAYLOAD="- Fix CVE-2026-35501, Bypass of a configured island trust anchor underneath an insecure parent from an attacker-controlled NSEC record."
if is_security_release "$UNBOUND_PAYLOAD"; then
  assert_eq "0" "0" "Unbound 1.26.2 payload recognized as security release"
else
  assert_eq "0" "1" "Unbound 1.26.2 payload recognized as security release"
fi
UNBOUND_THRESH=$(get_threshold_seconds "$UNBOUND_PAYLOAD" 0 false)
assert_eq "43200" "$UNBOUND_THRESH" "Unbound 1.26.2 gets 12h threshold"

# Test 6: Downgrade guard across prefixes & double-digit versions
if is_downgrade "2026.10.0" "2026.9.0"; then
  assert_eq "0" "0" "Downgrade detected: 2026.10.0 -> 2026.9.0"
else
  assert_eq "0" "1" "Downgrade detected: 2026.10.0 -> 2026.9.0"
fi

if is_downgrade "2026.9.0" "2026.10.0"; then
  assert_eq "1" "0" "Upgrade allowed: 2026.9.0 -> 2026.10.0"
else
  assert_eq "1" "1" "Upgrade allowed: 2026.9.0 -> 2026.10.0"
fi

if is_downgrade "release-1.26.2" "release-1.26.10"; then
  assert_eq "1" "0" "Upgrade allowed: release-1.26.2 -> release-1.26.10"
else
  assert_eq "1" "1" "Upgrade allowed: release-1.26.2 -> release-1.26.10"
fi

if is_downgrade "release-1.26.10" "release-1.26.2"; then
  assert_eq "0" "0" "Downgrade detected: release-1.26.10 -> release-1.26.2"
else
  assert_eq "0" "1" "Downgrade detected: release-1.26.10 -> release-1.26.2"
fi

if is_downgrade "release-1.26.2" "1.26.2"; then
  assert_eq "1" "0" "Equal version across prefix difference not treated as downgrade"
else
  assert_eq "1" "1" "Equal version across prefix difference not treated as downgrade"
fi

# Test 7: 4-layer tag/release filtering (requires jq)
if command -v jq >/dev/null 2>&1; then
  RELEASES_JSON='[
    {"tag_name":"2025.12.1","prerelease":false,"draft":false},
    {"tag_name":"2026.11.0-rc1","prerelease":false,"draft":false},
    {"tag_name":"2026.11.0","prerelease":true,"draft":false},
    {"tag_name":"2026.10.0","prerelease":false,"draft":false},
    {"tag_name":"2026.9.0","prerelease":false,"draft":false}
  ]'
  BEST_REL=$(echo "$RELEASES_JSON" | filter_stable_releases_json)
  assert_eq "2026.10.0" "$BEST_REL" "4-layer release filter selects highest stable (ignores backport .[0] and rc/prerelease)"

  TAGS_JSON='[
    {"name":"release-1.26.2_rc1"},
    {"name":"release-1.26.1"},
    {"name":"release-1.26.10"},
    {"name":"release-1.26.2"},
    {"name":"nightly-20261126"}
  ]'
  BEST_TAG=$(echo "$TAGS_JSON" | filter_stable_tags_json)
  assert_eq "release-1.26.10" "$BEST_TAG" "4-layer tag filter picks highest semver release-1.26.10"
else
  echo "  [SKIP] jq not installed locally; skipping jq JSON filter assertions"
fi

# Release date fallback from the pending table
PENDING_FILE=$(mktemp)
cat > "$PENDING_FILE" <<'EOT'
| Component | Target Version | Upstream Released | Ready At (UTC) | Policy / Buffer | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Pi-hole | `2026.12.0` | 2026-12-10T08:00:00Z | 2026-12-11 08:00 UTC | Standard Release (24h) | ⏳ Cooling |
EOT
assert_eq "2026-12-10T08:00:00Z" "$(pending_release_date "$PENDING_FILE" Pi-hole 2026.12.0)" "Pending date is reused for the same version"
assert_eq "" "$(pending_release_date "$PENDING_FILE" Pi-hole 2026.12.1)" "Pending date is not reused for another version"
assert_eq "" "$(pending_release_date "$PENDING_FILE" Unbound 2026.12.0)" "Pending date is not reused for another component"
rm -f "$PENDING_FILE"
assert_eq "" "$(pending_release_date "$PENDING_FILE" Pi-hole 2026.12.0)" "Missing pending file gives no date"

# Image tag and registry status
VERSION_TMP=$(mktemp)
printf 'PIHOLE_VERSION=2026.12.0\nUNBOUND_VERSION=release-1.26.3\n' > "$VERSION_TMP"
assert_eq "2026.12.0-1.26.3" "$(image_tag_from_version_file "$VERSION_TMP")" "Image tag is built from the VERSION file"
rm -f "$VERSION_TMP"
if command -v jq >/dev/null 2>&1; then
  curl() { case "$*" in *token*) echo '{"token":"t"}' ;; *) printf 404 ;; esac; }
  assert_eq "404" "$(ghcr_manifest_status Owner/Repo 1.0)" "Unpublished tag reports 404"
  curl() { return 22; }
  assert_eq "000" "$(ghcr_manifest_status Owner/Repo 1.0)" "Registry failure is not reported as a missing image"
  unset -f curl
fi

echo "----------------------------------------"
echo "Results: $PASS_COUNT passed, $FAIL_COUNT failed."
[ "$FAIL_COUNT" -eq 0 ] || exit 1
