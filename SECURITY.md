# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability — especially anything involving
**leaked secrets, API keys, or credentials** in this repository or its
history — please report it privately rather than opening a public issue.

**Preferred channel:** open a [GitHub private security advisory](https://github.com/michael-timi/history_without_wall/security/advisories/new).

I'll acknowledge within 72 hours and aim to remediate within 7 days.

## What counts as a vulnerability

- Any credential (API key, OAuth token, client secret, private key) committed
  to the repo or visible in git history
- A `.env.example` containing real values instead of placeholders
- Hardcoded secrets in any tracked source file
- An overly-permissive `.gitignore` that fails to ignore a credential file
- Dependency vulnerabilities with a working exploit against this project

## Credential hygiene rules (for contributors)

1. **Never commit `.env`, `.env.local`, `client_secrets.json`, or `token.json`.**
   These are gitignored — if `git status` ever shows them as tracked,
   stop and tell the maintainer.
2. **`.env.example` contains placeholders only.** If you copy real values
   into it by mistake, do not commit; restore the file from `main`.
3. **Rotate before committing.** If you suspect a key was ever written to a
   tracked file, rotate the key at the provider before you push.
4. **Run `git diff --staged` before every commit** and scan for `sk-`,
   `AIzaSy`, `xoxb-`, `ghp_`, or other token-shaped strings.

## Generated artifacts

Per-episode output in `out/`, audio/video files, and any `stills_cache/` are
gitignored. They contain paid API output (Flux stills, ElevenLabs narration)
and should not be redistributed under this repo's MIT license.
