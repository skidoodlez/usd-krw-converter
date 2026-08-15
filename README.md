# USD → KRW Converter

A tiny FastAPI service that looks up the current USD/KRW exchange rate and
converts an amount between the two. The app itself is intentionally simple —
the point of this repo is the CI/CD pipeline around it: test, build, secure,
and deploy, all wired up in GitHub Actions.

## The application

Three endpoints, backed by the free [Frankfurter](https://www.frankfurter.app/)
exchange-rate API (no API key required):

| Endpoint            | Description                              |
|----------------------|-------------------------------------------|
| `GET /health`        | Liveness check                           |
| `GET /rate`           | Current USD → KRW rate                   |
| `GET /convert?amount=` | Converts a USD amount to KRW             |

If the upstream FX provider is unreachable or returns something unexpected,
the API responds with `502` rather than a raw stack trace — the only external
dependency in this app is untrusted at the boundary, so it's handled
explicitly.

### Running it locally

```bash
python -m venv .venv
.venv\Scripts\activate       # or `source .venv/bin/activate` on macOS/Linux
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Then visit `http://localhost:8000/docs` for interactive Swagger docs, or:

```bash
curl "http://localhost:8000/convert?amount=100"
```

### Running the container

```bash
docker build -t usd-krw-converter .
docker run -p 8000:8000 usd-krw-converter
```

Or pull the image built by the pipeline itself:

```bash
docker pull ghcr.io/<owner>/<repo>:latest
docker run -p 8000:8000 ghcr.io/<owner>/<repo>:latest
```

### Running the tests

```bash
pytest --cov=app
```

External HTTP calls are mocked in tests (`unittest.mock`), so the test suite
is deterministic and doesn't depend on the real FX API being up.

## The pipeline

Two workflows live in `.github/workflows/`, both triggered on pushes and
pull requests targeting `main`:

**`ci-cd.yml`** — the main pipeline, split into independent jobs so failures
are easy to attribute:

1. **`lint-and-test`** — `ruff` for style/correctness, `pytest` with coverage.
2. **`sast`** — [Bandit](https://bandit.readthedocs.io/) scans the app code
   for common Python security anti-patterns (e.g. `eval`, hardcoded
   credentials, insecure deserialization).
3. **`sca`** — [pip-audit](https://pypi.org/project/pip-audit/) checks
   `requirements.txt` against known CVE databases (OSV). This is
   software composition analysis — most real-world vulnerabilities come from
   dependencies, not code you wrote yourself.
4. **`secret-scan`** — [Gitleaks](https://github.com/gitleaks/gitleaks)
   scans the full git history for committed credentials/tokens. This runs
   even on PRs, so a leaked secret is caught before it ever reaches `main`.
5. **`build-scan-push`** — depends on all four jobs above passing. Builds the
   Docker image, scans it with
   [Trivy](https://github.com/aquasecurity/trivy) for OS- and
   dependency-level CVEs (fails the build on `CRITICAL`/`HIGH`), and — only
   on a push to `main` — pushes that *exact same image* (by digest/tag, not
   a rebuild) to the GitHub Container Registry. Scanning and pushing the same
   artifact avoids a gap where what was scanned isn't what gets deployed.

**`codeql.yml`** — GitHub's native semantic code scanning, run as a separate
workflow (as GitHub recommends) so results show up in the repo's **Security**
tab alongside Dependabot alerts. Also runs weekly on a schedule to catch
newly-disclosed vulnerability patterns even without a code change.

`.github/dependabot.yml` keeps Python dependencies, the Docker base image,
and the Action versions themselves up to date on a weekly cadence — patching
isn't a one-time pipeline step, it's ongoing.

### Why these tools

- **Defense in depth, not one gate.** Static analysis (Bandit/CodeQL),
  dependency scanning (pip-audit), secret scanning (Gitleaks), and container
  scanning (Trivy) each catch a different class of problem — application
  logic, third-party code, credential leaks, and OS packages, respectively.
  No single tool covers all four.
- **Fail fast, fail cheap.** Lint/test/SAST/SCA/secret-scan run in parallel
  and gate the build — there's no point building and scanning a container
  image if the code doesn't even pass its own tests.
- **`GITHUB_TOKEN` over long-lived secrets.** Both Gitleaks (for the
  workflow's own PR annotations) and the GHCR push use the automatically
  scoped, expiring `GITHUB_TOKEN` rather than a personal access token.
- **Least privilege.** `permissions: contents: read` is set at the workflow
  level; the `build-scan-push` job elevates to `packages: write` only for
  itself, and only that job can push.
- **Fail on fixable, don't fail forever on unfixable.** Trivy runs with
  `ignore-unfixed: true`, so it only breaks the build for `CRITICAL`/`HIGH`
  vulnerabilities that have a published fix. The `python:3.12-slim` base
  image will always carry a handful of upstream Debian package CVEs with no
  patch released yet; failing the pipeline on those wouldn't make the app
  safer, it would just make the build permanently red and train everyone to
  ignore it. Fixable issues still hard-fail.
- **Push what you scanned.** The image pushed to GHCR is the identical image
  Trivy scanned earlier in the same job — no second build step that could
  silently produce a different artifact.
- **SHA-pinned third-party Action.** `aquasecurity/trivy-action` is pinned to
  its release commit SHA (with the version as a trailing comment) rather than
  a mutable tag — a tag can be force-moved upstream to point at different
  code, a SHA can't. GitHub-authored actions (`actions/*`, `docker/*`,
  `github/*`) are left on tags here since they're a lower-risk, well-audited
  source and SHA-pinning all of them would hurt readability for not much
  extra protection; on a real production pipeline I'd pin those too.

### What I'd add for a production system

This is scoped as a small, clean demo rather than a gold-plated setup. Given
more time, the next hardening steps would be: signing the pushed image with
[cosign](https://github.com/sigstore/cosign) and verifying the signature on
pull, and generating an SBOM (e.g. with Syft) alongside the image.

## AI tooling

Parts of this repo (workflow YAML scaffolding, boilerplate test mocks) were
drafted with AI assistance and reviewed/edited by hand; the pipeline design
and security tool choices reflect my own reasoning about what a small,
security-focused CI/CD pipeline should cover.
