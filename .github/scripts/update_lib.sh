#!/usr/bin/env bash
# Shared version filtering, downgrade protection, and security classification
# functions used by .github/workflows/update-checker.yml and unit tests.

# 4-layer stable filter regexes
STABLE_BLOCKLIST_REGEX='(?i)(alpha|beta|canary|debug|dev|devel|development|edge|experimental|insiders|next|nightly|pre[.\-]|preview|rc|rh|snapshot|temp|test|tmp|unstable)'
STABLE_ALLOWLIST_REGEX='^(v?\d+([.\-]\d+)*|release-\d+(\.\d+)*)$'

# Strip leading 'v' or 'release-' prefix so versions compare numerically
strip_version_prefix() {
  local ver="$1"
  echo "$ver" | sed -E 's/^(v|release-)//'
}

# Filter a GitHub /releases JSON array (stdin) and output the highest stable tag_name
filter_stable_releases_json() {
  jq -r \
    --arg block "$STABLE_BLOCKLIST_REGEX" \
    --arg allow "$STABLE_ALLOWLIST_REGEX" \
    'map(select(
      .prerelease == false and
      .draft == false and
      (.tag_name | test($block) | not) and
      (.tag_name | test($allow))
    )) | .[].tag_name' | sort -V | tail -n1
}

# Filter a GitHub /tags JSON array (stdin) and output the highest stable tag name
filter_stable_tags_json() {
  jq -r \
    --arg block "$STABLE_BLOCKLIST_REGEX" \
    --arg allow "$STABLE_ALLOWLIST_REGEX" \
    '.[].name | select((test($block) | not) and test($allow))' | sort -V | tail -n1
}

# Filter a Docker Hub /tags JSON object (stdin) and output the highest stable tag name
filter_dockerhub_tags_json() {
  jq -r \
    --arg block "$STABLE_BLOCKLIST_REGEX" \
    '.results[].name | select(test("^(v?\\d+([.\\-]\\d+)*)$") and (test($block) | not))' | sort -V | tail -n1
}

# Return 0 if $2 (new) is strictly older than $1 (current), 1 otherwise
is_downgrade() {
  local current_raw="$1"
  local new_raw="$2"
  local current new
  current=$(strip_version_prefix "$current_raw")
  new=$(strip_version_prefix "$new_raw")
  [ "$(printf '%s\n%s\n' "$current" "$new" | sort -V | head -n1)" = "$new" ] && [ "$current" != "$new" ]
}

# Return 0 if release notes / commit message indicate a security or CVE fix
is_security_release() {
  local text="$1"
  printf '%s\n' "$text" | tr '\r\n' '  ' | grep -Eiq "CVE-[0-9]{4}-[0-9]+|\b(critical|high)[[:space:]-]severit|severity:[[:space:]]*(critical|high)|\brce\b|remote[[:space:]-]+code[[:space:]-]+execution|denial[[:space:]-]+of[[:space:]-]+service|\bDoS\b|dnssec[[:space:]-]+bypass|cache[[:space:]-]+poisoning|\bpoisoning\b|\bspoofing\b|buffer[[:space:]-]+overflow|memory[[:space:]-]+corruption|privilege[[:space:]-]+escalation|arbitrary[[:space:]-]+code|vulnerabilit(y|ies)|security[[:space:]-]+(patch|fix|update|advisory|issue)|zero[ -]day|0[ -]day"
}

# Extract a concise human-readable reason for security classification
extract_security_reason() {
  local text="$1"
  local flat_text
  flat_text=$(printf '%s\n' "$text" | tr '\r\n' '  ')
  local cve
  cve=$(printf '%s\n' "$flat_text" | grep -Eio "CVE-[0-9]{4}-[0-9]+" || true)
  cve=$(printf '%s\n' "$cve" | sed -n '1p')
  if [ -n "$cve" ]; then
    echo "CVE detected: $(echo "$cve" | tr '[:lower:]' '[:upper:]')"
    return
  fi
  local kw
  kw=$(printf '%s\n' "$flat_text" | grep -Eio "\b(critical|high)[[:space:]-]severit|\brce\b|remote[[:space:]-]+code[[:space:]-]+execution|denial[[:space:]-]+of[[:space:]-]+service|\bDoS\b|dnssec[[:space:]-]+bypass|cache[[:space:]-]+poisoning|\bpoisoning\b|\bspoofing\b|buffer[[:space:]-]+overflow|memory[[:space:]-]+corruption|privilege[[:space:]-]+escalation|vulnerabilit[a-z]*|security[[:space:]-]+[a-z]+|zero[ -]day|0[ -]day" || true)
  kw=$(printf '%s\n' "$kw" | sed -n '1p')
  if [ -n "$kw" ]; then
    echo "Security indicator: $kw"
    return
  fi
  echo "Security alert"
}

# Calculate required cooling buffer threshold in seconds
get_threshold_seconds() {
  local text="$1"
  local override_hours="${2:-0}"
  local force_immediate="${3:-false}"

  if [ "$force_immediate" = "true" ]; then
    echo 0
    return
  fi
  if [ "$override_hours" -gt 0 ] 2>/dev/null; then
    echo $(( override_hours * 3600 ))
    return
  fi
  if is_security_release "$text"; then
    echo 43200 # 12 hours
  else
    echo 86400 # 24 hours
  fi
}
