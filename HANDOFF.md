# Handoff: Pi-hole + Unbound Container

## Current handoff (2026-12-29)

**Goal.** One Docker image running Pi-hole with its own Unbound resolver, which publishes new upstream versions by itself. The latest request: "verify as much as you can and work on the backlog items".

**Status.** The fixes for D1-D5, D7, D8 and D10-D16 are written and tested locally, and committed on the branch `fix/reliability` for a pull request. The published image does not have them until it is merged and published.

**True now**
- All five test suites pass, also in a clean copy without `local-deploy/`.
- Clock recovery works in disposable VMs on amd64 and arm64, from 1970 and from 60 days back.
- No changed workflow has run on GitHub. No new arm64 image was built: the changed files were tested on top of the published one.
- Nothing is left running, and the live container was not touched.

**Key decisions and constraints**
- The repository is public. Keep private addresses, credentials and personal details out of tracked files, including this one and `Review.md`.
- Pushing to `master` does not publish an image. Publishing `:latest` affects every user, so ask the maintainer first.
- Do not test on the container that is serving DNS. Never give a test container `SYS_TIME` on that host: it changes the host clock. Use a VM.
- Where an auto-restart tool such as `autoheal` runs, start deliberately broken test containers with `--no-healthcheck`.
- Design decisions are in [`Review.md`, section 2](Review.md#2-recent-work).

**Tried and ruled out**
- `dig +short` exit codes as a health test: 0 even on `SERVFAIL`.
- `wget --timeout` as a time limit: it retries 20 times without `--tries=1`.
- A full build timestamp alone for D3: a stale clock can be later than the build.
- Testing recovery with Pi-hole's own NTP client on: it can correct the clock and hide a fault.

**Files changed** (on `fix/reliability`, none deployed)
- New: `docker/clock-sync.sh`, `environment/tests/test_clock_sync.py`, `HANDOFF.md`, `Review.md`
- Image: `docker/Dockerfile`, `docker/custom-entrypoint.sh`, `docker/unbound-pihole.conf`
- CI: `.github/scripts/update_lib.sh` and all four workflows
- Tests and docs: `environment/tests/`, `README.md`, `TEST_GUIDE.md`, `TEST_RESULTS.md`
- Gitignored: `local-deploy/docker-compose.yml`, `TASKS.md`, `PROJECT_STATUS.md`, `CLAUDE.md`, `GEMINI.md`, `knowledge.md`

**Next step.** Check that `ci-tests.yml` is green on the pull request. Start `docker-publish.yml` by hand on GitHub from `fix/reliability`: both architectures must pass and `publish-manifest` must be skipped. Then merge and dispatch `docker-publish.yml` from `master` (T5 in `TASKS.md`); check that both architectures pass. The README already describes the new image, so publish soon after merging.
