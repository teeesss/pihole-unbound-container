# Handoff: Pi-hole + Unbound Container

## Current handoff (2026-12-29)

**Goal.** One Docker image running Pi-hole with its own Unbound resolver, which publishes new upstream versions by itself.

**Status.** The fixes for D1-D5, D7, D8 and D10-D16 are merged (PR #1, `03b254f`) and in the published `:latest`.

**True now**
- Both architectures were built and tested on GitHub. A branch run does not publish.
- The maintainer's production container runs the new image with the strict healthcheck and is healthy.
- The changed `update-checker.yml` and `ntp-verifier.yml` have not run on GitHub yet.
- Nothing has been tested on a real Raspberry Pi.

**Key decisions and constraints**
- The repository is public. Keep private addresses, credentials and personal details out of tracked files.
- Pushing to `master` does not publish an image. Publishing `:latest` affects every user, so ask the maintainer first.
- The `gh` token used for development cannot merge pull requests or start workflows (HTTP 403). The maintainer does both on GitHub.
- Do not test on the container that is serving DNS. Never give a test container `SYS_TIME` on that host: it changes the host clock. Use a VM.
- Design decisions are in [`Review.md`, section 2](Review.md#2-recent-work).

**Tried and ruled out**
- `dig +short` exit codes as a health test: 0 even on `SERVFAIL`.
- `wget --timeout` as a time limit: it retries 20 times without `--tries=1`.
- Testing recovery with Pi-hole's own NTP client on: it can correct the clock and hide a fault.

**Next step.** After the next scheduled `update-checker.yml` run on `master`, check that its `registry` step finds the current image and does not start a rebuild (T6 in `TASKS.md`).
