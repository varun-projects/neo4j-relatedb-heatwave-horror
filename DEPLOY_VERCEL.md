# Deploying frankenstein-hvi-app to Vercel

**What gets deployed:**
- **CDN:** the static 3D map (`public/index.html`) and `public/report.json`.
- **Function:** the FastAPI app (`app.py`) as one Vercel Function.

The heavy work (downloading satellite and census data, H3 geometry, simulation, checks) runs **before** deployment, on your machine or in GitHub Actions. Vercel only serves the results. This keeps the function small: fastapi, numpy and relate-db, with no h3, pandas or requests.

Vercel facts below come from the Vercel docs as of December 2026:
- [Python runtime](https://vercel.com/docs/functions/runtimes/python)
- [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi)

**Not yet done:** I have not deployed this project. Section 6 lists what to check on the first deployment.

---

## 1. How the project fits Vercel

| Vercel rule | How this project meets it |
|---|---|
| Vercel looks for an `app` object in `app.py` (or `index.py`, `main.py`, ...) at the project root | `app.py` defines `app = FastAPI(...)` |
| Dependencies come from `requirements.txt` or `pyproject.toml` | Both list the same runtime packages: `fastapi`, `numpy`, `relate-db` |
| Python version from `.python-version` (3.12 default, 3.13 and 3.14 available) | `.python-version` contains `3.12` |
| `public/` files are served by the CDN at the root URL. Do not `app.mount()` it | `public/index.html` becomes `/` and `/index.html`. The app does not mount `public/` |
| Relative file paths resolve from the project root | `config.DATA_DIR` is an absolute path derived from the package location |
| Python bundle limit is 500 MB uncompressed. Exclude what the function does not need | `vercel.json` `excludeFiles` drops tests, scripts, `public/` and local Relate stores |
| `maxDuration` per function in `vercel.json` | `app.py` is set to 30 s (the first request also builds the in-memory graph) |

## 2. Before you deploy: build the artefacts

The deployment needs these files, committed or present in the upload:
- `data/programme.json`
- `data/karlsruhe-r8.json.gz`
- `data/index.json`
- `data/facilities.json`
- `public/index.html`
- `public/report.json`

```powershell
cd C:\Users\varun\Downloads\neo4j_relate_hackathon\frankenstein-hvi-app
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-build.txt
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m frankenstein_hvi all
```

Then check:
- **Report:** `data/report.json` shows `"passed"` equal to `"total"`, or at least that every failure is understood.
- **Real data:** `data/karlsruhe-r8.json.gz` has `provenance.layers` starting with `real:`. Any `SYNTHETIC FALLBACK` means a download failed.
- **Map:** `public/index.html` exists. It is about 1 MB because the data is embedded.

**On this Windows machine,** Python's `requests` and `pip` fail certificate checks. Use one of these:
- Fix the certificate chain, for example set `REQUESTS_CA_BUNDLE` and `pip config set global.cert` to your organisation's CA bundle.
- Run the build in Colab or WSL.
- Use the GitHub Actions workflow (option B).

Do not disable certificate verification.

## 3. Option A: deploy from your machine with the Vercel CLI

1. Install Node.js 18+ (Node 26 is present on this machine), then sign in:
   ```powershell
   npx vercel@latest login
   ```
2. From the project folder, link and deploy a preview:
   ```powershell
   cd C:\Users\varun\Downloads\neo4j_relate_hackathon\frankenstein-hvi-app
   npx vercel@latest            # first run: answers create/link the project; framework is detected as FastAPI
   ```
   When asked for settings, keep the defaults. Leave the build command empty and the output directory unset. Vercel detects FastAPI from `requirements.txt`.
3. Open the preview URL and run the smoke tests in section 5.
4. Promote to production:
   ```powershell
   npx vercel@latest deploy --prod
   ```

Without an account, `npx vercel@latest deploy --temporary` deploys and prints a claim link.

`.vercelignore` keeps `.venv`, tests, scripts, caches and local `.rl` files out of the upload. It must not exclude `data/` or `public/`.

## 4. Option B: GitHub repository plus Actions

1. Make `frankenstein-hvi-app` the root of its own Git repository, so `.github/workflows/` is at the repository root. Push it to GitHub.
   - If it stays a subfolder of a larger repository, set **Root Directory** to `frankenstein-hvi-app` in the Vercel project settings. Move the workflow to the parent repository's `.github/workflows/`, with `working-directory: frankenstein-hvi-app` on its steps.
2. **Choose one deployment mode:**
   - **Commit the artefacts:** run section 2 locally, commit `data/` and `public/`, and import the repository in Vercel (Add New > Project). Every push then deploys. No secrets needed.
   - **Build in CI:** use `.github/workflows/build-and-deploy.yml`. It installs the build dependencies, runs `python -m frankenstein_hvi all`, runs the tests and deploys with the Vercel CLI. Add three repository secrets:
     - `VERCEL_TOKEN`: create it at vercel.com > Account Settings > Tokens, with the narrowest scope and an expiry.
     - `VERCEL_ORG_ID` and `VERCEL_PROJECT_ID`: from `.vercel/project.json` after running `npx vercel link` once locally.
     Then run the workflow from the Actions tab. Never put the token in a file or the workflow itself.
3. If you use the Git integration and the CI workflow together, disable automatic Git deployments in Vercel. Otherwise a push deploys the stale artefacts first.

## 5. Smoke tests after deployment

Replace `<url>` with the deployment URL.

| Request | Expected |
|---|---|
| `<url>/` or `<url>/index.html` | The 3D map. Hexagons over Karlsruhe, a "Drone Programme" panel, top-bar drone buttons |
| `<url>/report.json` | The check report |
| `<url>/api/health` | `"ok": true`, `"hexagons": 331`. The `"graph"` field says `not built yet` until a graph endpoint is called |
| `<url>/api/score?exposure=0.8&sensitivity=0.1&adaptive=0.1&top=5` | 5 ranked hexagons |
| `<url>/api/graph/counts` | Node counts (`Hexagon: 331`). A 503 here means relate-db did not load (section 6) |
| `<url>/api/graph/can?agent=dispatcher-bot&action=deploy_health` | `"allowed": false` |
| `<url>/api/what-if/social?drones=3` | A social score for the 10 deployed hexagons |
| `<url>/docs` | FastAPI interactive docs |

PowerShell:
```powershell
Invoke-RestMethod <url>/api/health
Invoke-RestMethod "<url>/api/graph/counts"
```

## 6. Things to verify on the first deployment

1. **relate-db on Vercel's runtime.** Vercel builds on Linux with Python 3.12. I did not confirm a `relate-db` wheel exists for that platform and version. The earlier hackathon entries recorded that the Python wheel installed on Amazon Linux 2023, while the separate `relate` CLI binary did not. To check before deploying:
   ```powershell
   pip download relate-db --no-deps --only-binary=:all: --python-version 3.12 --platform manylinux_2_28_x86_64 -d $env:TEMP\rdb
   ```
   If no wheel is found:
   - Try `3.13` in `.python-version`.
   - Or accept that the graph endpoints return 503 while the map and scoring still work.
   - Or host the API elsewhere and keep only `public/` on Vercel.
2. **Cold start.** The first graph request builds the in-memory graph: about 330 hexagons, 2,000 facts and judgments, and the org chart. If it is slow, raise `maxDuration` in `vercel.json`. Instances are reused, so later requests are fast.
3. **`/` routing.** `public/index.html` should be served at `/`. If `/` reaches the function instead, the app redirects to `/index.html`.
4. **Bundle size.** Check the function size in the deployment's build log. It should be well under 500 MB, mostly numpy.
5. **Map dependencies.** The page loads MapLibre, deck.gl and jsPDF from `unpkg.com` and `cdn.jsdelivr.net`, and tiles from `basemaps.cartocdn.com`. The visitor's browser must be able to reach them.

## 7. Updating
- **New data:** run `python -m frankenstein_hvi all --rebuild` locally (or the workflow with "rebuild" ticked), then redeploy.
- **New scenario settings:** edit `frankenstein_hvi/config.py` or the constants at the top of `drone_model.py`, run `simulate`, `check` and `render`, then redeploy.
- **Map changes from the notebook:** run `python scripts/extract_template.py`, then `render`, then redeploy.

## 8. Security notes
- The API is read-only and has no authentication. It exposes only derived, public-source data and simulated values. Add authentication before adding anything that writes or reveals non-public data.
- Keep tokens in Vercel or GitHub secrets, never in the repository. Earlier in this project a GitHub token was pasted into chat and a text file. Revoke it if not already done.
