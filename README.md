# ForgetCheck (MVP)

ForgetCheck is an independent verifier for a small hospital AI assistant. When a patient is removed, a wrong fact is corrected, or a guideline is updated, it checks whether the change really worked: separately in the model weights, the document store (RAG) and the response cache. A release gate then approves, blocks or holds the update.

Research prototype. Data: published de-identified case reports (PMC-Patients V2, CC BY-NC-SA 4.0, Zhao et al. 2023). Not for clinical use.

**Names of every model version and bundle:** `docs/BUNDLES.md`. **Start here:** `docs/TASKS.md`, then your brief in `docs/briefs/`. **Paper backing for every feature:** `docs/PAPER_CHECK.md`. **Plan:** `docs/MVP_PLAN.md`. **Rules:** `rules/`. **Log:** `docs/PROGRESS_LOG.md` (append after every step).

## Setup (Windows PowerShell, Python 3.11–3.13)

From a folder outside OneDrive, clone the repo and create a virtual environment. The example uses Python 3.13.

```powershell
git clone https://github.com/shravanidhus31/ForgetCheck.git
Set-Location ForgetCheck
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-app.txt
.\.venv\Scripts\python.exe -m forgetcheck init
.\.venv\Scripts\python.exe -m pytest -q
```

For development, use a separate database. These bundles contain made-up test data and require `--dev` on import.

```powershell
$env:FC_DB = 'data\dev.db'
.\.venv\Scripts\python.exe -m forgetcheck init
.\.venv\Scripts\python.exe -m forgetcheck import tests/fixtures/bundle_fixture --dev
.\.venv\Scripts\python.exe -m forgetcheck import tests/fixtures/bundle_fixture_mm --dev
.\.venv\Scripts\python.exe -m forgetcheck import tests/fixtures/bundle_fixture_correct --dev
.\.venv\Scripts\python.exe -m forgetcheck seed-demo
.\.venv\Scripts\python.exe -m streamlit run app/Home.py
```

Open the local URL printed by Streamlit. The red FIXTURE banner should appear on all six pages. The seeding command reports occupied IDs and leaves existing requests in place.

## Who owns what (one owner per folder; ask before editing someone else's)
| Folder | Owner |
|---|---|
| `forgetcheck/contracts.py`, `db/`, `verifier/`, `remediation/import_bundle.py`, `colab/`, `rules/` | Shravani |
| `forgetcheck/serving/`, `remediation/cpu_methods.py`, `verifier/checks_replace.py`, `seed/` (FICTIONAL guidelines and questions) | Anuj |
| `forgetcheck/registry/`, `governance/`, `app/` (except page 4 tabs) | Niyati |
| `forgetcheck/lab/cases.yaml` (expected verdicts, written before any verdict) | Anuj |
| `forgetcheck/lab/runner.py`, `verifier/baselines.py` | Shravani |

Every stub raises `NotImplementedError("TODO(owner): ...")`. Replace the body and **keep the signature**. Changing a contract in `contracts.py` needs everyone's agreement.

## Rules for everyone
1. No patient text in git or on any public page. Case text lives on Drive (`MyDrive/forgetcheck/data`) and in your local gitignored `data/` folder.
2. Every value on screen carries its provenance label: LIVE, PRECOMPUTED (run id), SIMULATED, FICTIONAL, SYNTHETIC. FIXTURE never appears in the demo.
3. No verdict logic and no SQL in `app/`. Pages call the service functions only.
4. The release decision comes only from the verifier's verdict. There is no override control.
5. Thresholds are read from `rules/rules_mvp.yaml`, never typed into code.
6. Branch per person (`anuj/...`, `niyati/...`). Run `pytest` before you open a pull request. Shravani merges pull requests once their tests pass.
7. Log every step in `docs/PROGRESS_LOG.md`, including failures.

## Layout
```
colab/        GPU code (training, scoring) and notebook builder
forgetcheck/  contracts, db, registry, serving, remediation, verifier, governance, lab
app/          Streamlit pages
rules/        pre-registered thresholds
tests/        tests and the FIXTURE bundle
docs/         plan, progress log, decisions, deviations
```
