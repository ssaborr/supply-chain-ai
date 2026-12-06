# DevSecOps Gate Demo — Create a Failure, Then Clean It

This document gives you a **trigger snippet and a clean snippet for each gate check**. The trigger creates the demo file or change, runs the same check CI runs, and pushes it. The clean snippet removes or restores the demo change, re-runs the check, and pushes the cleanup.

You do not need to delete or edit anything by hand. Run the clean snippet right after the trigger.

> **Before you start:** run these commands from the repository root in PowerShell, and commit or stash your own work first. The trigger snippets create real commits on `main` so GitHub Actions runs. If you do not want demo commits in `main`, use a throwaway branch and open a pull request to `main` instead.

The workflow is `.github/workflows/devsecops.yml`. The gates are linked:

```text
Gate 1: secret-detection
  └─ Gate 2: sast-and-sca          (needs Gate 1)
       └─ Gate 3: test-and-mlsecops (needs Gate 2)
            └─ Gate 4: container-security (needs Gate 3)
```

If a later gate is **skipped**, the real failure is the first red gate above it. Clean that gate first, push the cleanup, and the next gate will run.

---

## Current repo status

| Gate | Current status |
|---|---|
| Gate 1 — Gitleaks | Green unless the last commit contains a secret. |
| Gate 2 — Bandit / pip-audit / npm audit | **Red** — `npm audit --audit-level=critical` reports 2 critical advisories (`@angular/build`, `piscina`). |
| Gate 3 — pytest / MLSecOps | Green — 22 tests pass after `pytest-asyncio` is installed. |
| Gate 4 — Docker + Trivy | Frontend build passes. Backend Docker build and Trivy need to be verified. |

Because Gate 2 is already red, Gates 3 and 4 are skipped until Gate 2 is fixed. The Angular cleanup is in section **2C**.

---

## Gate 1 — Gitleaks secret detection

### Why it fails

Gitleaks scans the last commit (`HEAD~1..HEAD`) for secret patterns. A GitHub personal access token starts with `ghp_` and is detected as a secret. When Gate 1 fails, Gates 2–4 are skipped.

The demo token is generated at runtime with a high-entropy suffix. A low-entropy value such as 36 `A` characters is **not** detected because the GitHub token rule also requires entropy.

### Trigger

```powershell
$suffix = "aB3dE5fG7hI9jK1lM3nO5pQ7rS9tU1vW3xY5"
$fake = "ghp_" + $suffix
$content = 'GITHUB_TOKEN = "' + $fake + '"'
Set-Content BackEnd/app/demo_gate1_leak.py $content

git add BackEnd/app/demo_gate1_leak.py
git commit -m "demo(gate1): fake GitHub token"
git push origin main
```

The last commit now contains a fake `ghp_...` token, so Gate 1 fails.

### Clean

```powershell
Remove-Item -Force BackEnd/app/demo_gate1_leak.py -ErrorAction SilentlyContinue
git add -A -- BackEnd/app/demo_gate1_leak.py
git commit -m "demo(gate1): remove fake token" --allow-empty
git push origin main
```

The cleanup commit contains no secret, so Gate 1 passes. The fake token remains in the previous commit, but Gitleaks only scans the last commit. For a real secret, rotate it and rewrite history with `git filter-repo` or BFG.

---

## Gate 2 — Bandit SAST, pip-audit, and npm audit

Gate 2 has three checks:

- `bandit -r BackEnd/app -ll -f screen` — fails on MEDIUM or HIGH Python findings.
- `pip-audit -r BackEnd/requirements.txt --ignore-vuln PYSEC-2026-1325` — fails on new Python CVEs.
- `npm audit --audit-level=critical` — fails on CRITICAL Node advisories.

### Why it fails

- Bandit flags `subprocess.call(..., shell=True)` as **B602 (HIGH)**.
- `pip-audit` flags known CVEs in old pinned packages.
- `npm audit` flags `piscina` and `@angular/build` as **critical** in the current lockfile.

### 2A. Trigger with Bandit

```powershell
@'
import subprocess

def demo():
    subprocess.call("whoami", shell=True)
'@ | Set-Content BackEnd/app/demo_gate2_bandit.py

python -m pip install bandit
python -m bandit -r BackEnd/app -ll -f screen

git add BackEnd/app/demo_gate2_bandit.py
git commit -m "demo(gate2): Bandit shell=True finding"
git push origin main
```

Bandit exits non-zero because `shell=True` is HIGH severity. Gate 2 fails.

### 2A. Clean Bandit

```powershell
Remove-Item -Force BackEnd/app/demo_gate2_bandit.py -ErrorAction SilentlyContinue

python -m bandit -r BackEnd/app -ll -f screen

git add -A -- BackEnd/app/demo_gate2_bandit.py
git commit -m "demo(gate2): remove Bandit trigger" --allow-empty
git push origin main
```

Bandit passes again (0 MEDIUM/HIGH; 18 LOW are ignored by `-ll`).

### 2B. Trigger with npm audit

Run this **only after** you have cleaned the current Angular criticals with **2C**. Otherwise the repo is already red for `@angular/build`.

```powershell
cd FrontEnd
npm install --save-dev piscina@5.0.0
npm audit --audit-level=critical

git add package.json package-lock.json
git commit -m "demo(gate2): vulnerable piscina"
git push origin main
```

`piscina@5.0.0` is in the vulnerable `5.0.0 - 5.3.1` range, so `npm audit` exits 1.

### 2B. Clean npm audit

```powershell
cd FrontEnd
npm uninstall piscina
npm audit --audit-level=critical

git add package.json package-lock.json
git commit -m "demo(gate2): remove vulnerable piscina" --allow-empty
git push origin main
```

### 2C. Fix the real npm criticals

`npm audit fix` does **not** clear the current criticals. `npm audit fix --force` would install Angular 18 and break the app. Use the Angular v21-lts versions instead:

```powershell
cd FrontEnd

npm install @angular/common@21.2.27 `
  @angular/compiler@21.2.27 `
  @angular/core@21.2.27 `
  @angular/forms@21.2.27 `
  @angular/platform-browser@21.2.27 `
  @angular/router@21.2.27

npm install --save-dev @angular/build@21.2.32 `
  @angular/cli@21.2.32 `
  @angular/compiler-cli@21.2.27

npm install
npm audit --audit-level=critical
npm run build

git add package.json package-lock.json
git commit -m "fix(deps): update Angular to clear npm criticals"
git push origin main
```

Expected result: **0 critical**, 1 high, 10 moderate. Gate 2 only blocks critical, so it passes.

### 2D. Optional — trigger with pip-audit

```powershell
Copy-Item BackEnd/requirements.txt BackEnd/requirements.demo-orig -Force
Add-Content BackEnd/requirements.txt "requests==2.19.0"
python -m pip install pip-audit
python -m pip_audit -r BackEnd/requirements.txt --ignore-vuln PYSEC-2026-1325

git add BackEnd/requirements.txt BackEnd/requirements.demo-orig
git commit -m "demo(gate2): vulnerable requests"
git push origin main
```

`requests==2.19.0` has known CVEs, so pip-audit exits non-zero.

### 2D. Optional — clean pip-audit

```powershell
if (Test-Path BackEnd/requirements.demo-orig) {
    Copy-Item BackEnd/requirements.demo-orig BackEnd/requirements.txt -Force
}
Remove-Item -Force BackEnd/requirements.demo-orig -ErrorAction SilentlyContinue

python -m pip_audit -r BackEnd/requirements.txt --ignore-vuln PYSEC-2026-1325

git add -A -- BackEnd/requirements.txt BackEnd/requirements.demo-orig
git commit -m "demo(gate2): remove vulnerable requests" --allow-empty
git push origin main
```

The original `requirements.txt` is restored automatically.

---

## Gate 3 — pytest and MLSecOps guardrails

### Why it fails

Gate 3 runs `python -m pytest tests -v` with `JWT_SECRET_KEY` set to a CI-only value. A failing assertion makes pytest exit non-zero. Missing `pytest-asyncio` also causes all `async def` tests to fail with “async def functions are not natively supported.”

### Trigger

```powershell
@'
def test_demo_gate3_failure():
    assert False, "Intentional Gate 3 demo failure"
'@ | Set-Content BackEnd/tests/test_demo_gate3_failure.py

cd BackEnd
python -m pip install pytest pytest-asyncio
$env:JWT_SECRET_KEY = "ci-test-only-not-a-real-secret"
python -m pytest tests/test_demo_gate3_failure.py -q

cd ..
git add BackEnd/tests/test_demo_gate3_failure.py
git commit -m "demo(gate3): failing pytest"
git push origin main
```

The assertion fails, so Gate 3 is red.

### Clean

```powershell
Remove-Item -Force BackEnd/tests/test_demo_gate3_failure.py -ErrorAction SilentlyContinue

cd BackEnd
$env:JWT_SECRET_KEY = "ci-test-only-not-a-real-secret"
python -m pytest tests -q
cd ..

git add -A -- BackEnd/tests/test_demo_gate3_failure.py
git commit -m "demo(gate3): remove failing pytest" --allow-empty
git push origin main
```

Expected result: **22 passed**. If you see the “async def functions are not natively supported” error, run `python -m pip install pytest-asyncio`.

---

## Gate 4 — Docker build and Trivy

Gate 4 builds the **real** backend and frontend images, then scans them with Trivy at `CRITICAL,HIGH` severity with exit code 1. The snippets below temporarily change the real `BackEnd/Dockerfile` so GitHub Actions fails, and keep a backup file so the clean snippet can restore it exactly.

### Why it fails

- A Dockerfile `COPY` that references a missing file makes `docker build` fail.
- An old base image or a vulnerable Python package makes Trivy report CRITICAL/HIGH CVEs and exit 1.

### 4A. Trigger with a broken Dockerfile

> If the real backend image already fails to build (for example at `insightface`), fix section **4C** first. Otherwise the build can fail before it reaches the demo `COPY` line.

```powershell
Copy-Item BackEnd/Dockerfile BackEnd/Dockerfile.demo-orig -Force
@'
COPY this_file_does_not_exist.txt .
'@ | Add-Content BackEnd/Dockerfile

docker build -t supply-chain-backend-demo:latest ./BackEnd

git add BackEnd/Dockerfile BackEnd/Dockerfile.demo-orig
git commit -m "demo(gate4): broken Dockerfile"
git push origin main
```

Docker build fails because `this_file_does_not_exist.txt` is not in the build context. Gate 4 is red at the build step.

### 4A. Clean

```powershell
if (Test-Path BackEnd/Dockerfile.demo-orig) {
    Copy-Item BackEnd/Dockerfile.demo-orig BackEnd/Dockerfile -Force
}
Remove-Item -Force BackEnd/Dockerfile.demo-orig -ErrorAction SilentlyContinue
docker rmi supply-chain-backend-demo:latest -f 2>$null

git add -A -- BackEnd/Dockerfile BackEnd/Dockerfile.demo-orig
git commit -m "demo(gate4): restore Dockerfile" --allow-empty
git push origin main
```

The original Dockerfile is restored automatically.

### 4B. Trigger with a vulnerable image

The real backend image must build successfully first. If it fails at `insightface`, fix that with section **4C** before using this trigger.

```powershell
Copy-Item BackEnd/Dockerfile BackEnd/Dockerfile.demo-orig -Force
@'
USER root
RUN pip install --no-cache-dir Django==1.11.0 requests==2.19.0
USER appuser
'@ | Add-Content BackEnd/Dockerfile

docker build -t supply-chain-backend-demo:latest ./BackEnd
docker run --rm -v //var/run/docker.sock:/var/run/docker.sock aquasec/trivy:latest image `
  --severity CRITICAL,HIGH --exit-code 1 supply-chain-backend-demo:latest

git add BackEnd/Dockerfile BackEnd/Dockerfile.demo-orig
git commit -m "demo(gate4): vulnerable image"
git push origin main
```

Trivy finds CRITICAL/HIGH CVEs in `Django==1.11.0` / `requests==2.19.0`, so it exits 1. On Windows, `//var/run/docker.sock` is the Docker Desktop socket path; on Linux use `/var/run/docker.sock`.

### 4B. Clean

```powershell
if (Test-Path BackEnd/Dockerfile.demo-orig) {
    Copy-Item BackEnd/Dockerfile.demo-orig BackEnd/Dockerfile -Force
}
Remove-Item -Force BackEnd/Dockerfile.demo-orig -ErrorAction SilentlyContinue
docker rmi supply-chain-backend-demo:latest -f 2>$null

git add -A -- BackEnd/Dockerfile BackEnd/Dockerfile.demo-orig
git commit -m "demo(gate4): restore Dockerfile" --allow-empty
git push origin main
```

### 4C. Fix a real backend Docker build

If the real backend build fails at `pip install -r requirements.txt`, `insightface` usually needs a compiler and GL libraries. Add these to `BackEnd/Dockerfile` before installing requirements:

```dockerfile
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libgomp1 \
    build-essential \
    cmake \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
```

For a smaller and safer runtime image, compile in a builder stage and copy only the installed packages and runtime libraries into the final stage.

### 4D. Fix real Trivy findings

1. Rebuild with current base images (`python:3.11-slim-bookworm`, `nginx:alpine-slim`).
2. Run `pip install --upgrade pip setuptools wheel` before installing `requirements.txt`.
3. Remove build tools from the final image.
4. For a CVE with no upstream fix, add `.trivyignore` with the CVE ID and a comment. Do not ignore fixable CVEs.

---

## Recommended order

1. Clean the existing Gate 2 npm criticals with **2C**.
2. Push and confirm Gate 1 → Gate 2 pass.
3. Gate 3 should pass with 22 tests.
4. Then test Gate 4 build/Trivy.

If a gate is skipped, scroll up to the first red gate and clean that one first.
