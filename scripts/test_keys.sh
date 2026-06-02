#!/usr/bin/env bash
set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env.local"

pass() { printf "  \033[32m✓\033[0m %s\n" "$1"; }
fail() { printf "  \033[31m✗\033[0m %s — %s\n" "$1" "$2"; }
section() { printf "\n\033[1m%s\033[0m\n" "$1"; }

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "FATAL: .env.local not found at ${ENV_FILE}"
  exit 1
fi

load_env() {
  python3 - "$ENV_FILE" <<'PY'
import pathlib
import shlex
import sys

env_path = pathlib.Path(sys.argv[1])
for raw in env_path.read_text().splitlines():
    line = raw.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    key = key.strip()
    value = value.split("#", 1)[0].strip().strip('"').strip("'")
    if key:
        print(f"export {key}={shlex.quote(value)}")
PY
}

eval "$(load_env)"

section "Gemini"
if [[ -z "${GEMINI_API_KEY:-}" ]]; then
  fail "GEMINI_API_KEY" "not set"
else
  tmp="$(mktemp)"
  code="$(curl -sS -o "${tmp}" -w '%{http_code}' "https://generativelanguage.googleapis.com/v1beta/models?key=${GEMINI_API_KEY}")"
  if [[ "${code}" == "200" ]]; then
    count="$(python3 - "$tmp" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    data = json.load(f)
print(len(data.get("models", [])))
PY
)"
    pass "GEMINI_API_KEY valid (${count} models visible)"
  else
    msg="$(python3 - "$tmp" <<'PY'
import pathlib, sys
print(pathlib.Path(sys.argv[1]).read_text()[:220].replace("\n", " "))
PY
)"
    fail "GEMINI_API_KEY" "HTTP ${code}: ${msg}"
  fi
  rm -f "${tmp}"
fi

section "OpenAI"
if [[ -z "${OPENAI_API_KEY:-}" ]]; then
  fail "OPENAI_API_KEY" "not set"
else
  tmp="$(mktemp)"
  code="$(curl -sS -o "${tmp}" -w '%{http_code}' "https://api.openai.com/v1/models" -H "Authorization: Bearer ${OPENAI_API_KEY}")"
  if [[ "${code}" == "200" ]]; then
    pass "OPENAI_API_KEY valid"
  else
    msg="$(python3 - "$tmp" <<'PY'
import pathlib, sys
print(pathlib.Path(sys.argv[1]).read_text()[:220].replace("\n", " "))
PY
)"
    fail "OPENAI_API_KEY" "HTTP ${code}: ${msg}"
  fi
  rm -f "${tmp}"
fi

section "ElevenLabs"
if [[ -z "${ELEVENLABS_API_KEY:-}" ]]; then
  fail "ELEVENLABS_API_KEY" "not set"
else
  tmp="$(mktemp)"
  code="$(curl -sS -o "${tmp}" -w '%{http_code}' "https://api.elevenlabs.io/v1/user/subscription" -H "xi-api-key: ${ELEVENLABS_API_KEY}")"
  if [[ "${code}" == "200" ]]; then
    details="$(python3 - "$tmp" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    data = json.load(f)
tier = data.get("tier", "?")
used = data.get("character_count", "?")
limit = data.get("character_limit", "?")
print(f"tier={tier}, {used}/{limit} chars used")
PY
)"
    pass "ELEVENLABS_API_KEY valid (${details})"
  elif python3 - "$tmp" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    data = json.load(f)
detail = data.get("detail", {})
raise SystemExit(0 if detail.get("status") == "missing_permissions" else 1)
PY
  then
    voice_id="${ELEVENLABS_VOICE_ID:-onwK4e9ZLuTAKqWW03F9}"
    code="$(curl -sS -o "${tmp}" -w '%{http_code}' "https://api.elevenlabs.io/v1/text-to-speech/${voice_id}" \
      -H "xi-api-key: ${ELEVENLABS_API_KEY}" \
      -H "Content-Type: application/json" \
      -H "Accept: audio/mpeg" \
      -d '{"text":"History Without Walls key test.","model_id":"eleven_multilingual_v2"}')"
    if [[ "${code}" == "200" ]]; then
      pass "ELEVENLABS_API_KEY valid for TTS (subscription read is disabled)"
    else
      msg="$(python3 - "$tmp" <<'PY'
import pathlib, sys
print(pathlib.Path(sys.argv[1]).read_text()[:220].replace("\n", " "))
PY
)"
      fail "ELEVENLABS_API_KEY" "TTS HTTP ${code}: ${msg}"
    fi
  else
    msg="$(python3 - "$tmp" <<'PY'
import pathlib, sys
print(pathlib.Path(sys.argv[1]).read_text()[:220].replace("\n", " "))
PY
)"
    fail "ELEVENLABS_API_KEY" "HTTP ${code}: ${msg}"
  fi
  rm -f "${tmp}"
fi

section "fal.ai"
if [[ -z "${FAL_KEY:-}" ]]; then
  fail "FAL_KEY" "not set"
else
  printf "  This will spend a tiny amount on one Flux Schnell image.\n"
  tmp="$(mktemp)"
  code="$(curl -sS -X POST -o "${tmp}" -w '%{http_code}' "https://fal.run/fal-ai/flux/schnell" \
    -H "Authorization: Key ${FAL_KEY}" \
    -H "Content-Type: application/json" \
    -d '{"prompt":"a single grey stone on a plain parchment background","image_size":"square","num_inference_steps":2,"num_images":1}')"
  if [[ "${code}" == "200" ]] && python3 - "$tmp" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    data = json.load(f)
raise SystemExit(0 if data.get("images") else 1)
PY
  then
    pass "FAL_KEY valid (test image generated)"
  else
    msg="$(python3 - "$tmp" <<'PY'
import pathlib, sys
print(pathlib.Path(sys.argv[1]).read_text()[:220].replace("\n", " "))
PY
)"
    fail "FAL_KEY" "HTTP ${code}: ${msg}"
  fi
  rm -f "${tmp}"
fi
