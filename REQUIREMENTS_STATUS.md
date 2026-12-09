# Raga Studio ? Requirements & Security Audit (Phase 10 Pre-Implementation)

**Audit date:** 2026-12-09 (local workspace audit)  
**Scope:** Repository state in `D:\Music_Instrument_AI` (no application code modified).  
**Evidence sources:** `AGENTS.md`, `README.md`, `PROJECT_PROGRESS.md`, source inspection, local command results.  
**Not performed / not fabricated:** No secrets inspected, no model training, no data deletion, no browser E2E, no cloud deployment verification.

## Audit Commands / Observed Evidence (actual)

| Check | Result (observed) |
|---|---|
| `git -c safe.directory=D:/Music_Instrument_AI status --short` | All project files/folders untracked (`?? ...`), including `.env.example`, code, docs; no commits on `master`. `.env` itself did not appear in status output but exists locally (ignored). |
| `git -c safe.directory=D:/Music_Instrument_AI check-ignore -v .env .venv node_modules data/private-audio data/pretrained frontend/node_modules` | Ignored by `.gitignore` (`.env`, `.venv/`, `node_modules/`, `data/*` covers data paths). |
| Alembic files | `0001`?`0005` present under `database/migrations/versions/`. |
| `alembic current` (with PostgreSQL 17 bin on PATH) | `0005_workspace_operations (head)`. |
| DB connectivity (with PostgreSQL 17 bin on PATH) | `SELECT 1` succeeded via configured settings; `psycopg` import OK. |
| Backend tests (this session, after Phase 9) | `pytest tests/test_report.py -q` => **4 passed**. `pytest -q` => **49 passed, 1 skipped in 49.33s**. |
| Frontend build (this session) | `npm.cmd run build` (Vite) => **PASS**. |
| Real report artifacts generated (this session) | `data/demo/sitar-sample-report.pdf` (150,569 bytes, 3 pages, PDF header) and `data/demo/rain-unknown-report.pdf` (105,143 bytes, 3 pages). |

## Repository / Migration / Security Inspection Notes

### Git ignore & untracked files
- `.gitignore` ignores `.venv/`, caches, `.env`/`.env.*` (except `.env.example`), `.local-mail/`, `node_modules/`, `dist/`, `build/`, `.vite/`, `/data/*` (keeps `data/.gitkeep`), model weights (`*.pt`, `*.pth`, `*.ckpt`), logs, OS junk.
- **Risk:** Repository has no commits and almost everything is untracked (`git status` shows `??` for project files). `.env` is ignored (not shown in status), but the lack of a commit baseline makes accidental `git add .`/secret exposure easier if ignore rules regress.
- `frontend/dist/` and `frontend/node_modules/` exist locally but are ignored by pattern.

### Database migration consistency
- Migration chain is linear: `0001 -> 0002 -> 0003 -> 0004 -> 0005` (`down_revision` links verified). Current DB is at `0005_workspace_operations (head)`.
- `0005` is additive (new tables/indexes/checks, nullable `prediction_failed_at`, seeded model registry row). Downgrade drops Phase 8 tables/column only.
- **Limitation:** Migration consistency was checked by code inspection + current head; no fresh migration-from-scratch test on an empty DB was executed during this audit.

### Security risks (observed)
- **No OAuth2 integration**; only local JWT password auth.
- **Secrets handling:** `.env` is ignored; `.env.example` contains placeholders. No secret values were inspected/reported. JWT secret required in settings.
- **Token storage:** Frontend stores access/refresh tokens in memory only (`frontend/src/api.js`) ? reduces XSS persistence risk but no HttpOnly cookie/CSRF design.
- **Rate limiting gaps:** In-memory per-process `RequestRateLimiter` covers login (`/api/auth/login`) and account email flows; no rate limit on upload/predict/report/admin endpoints; not distributed.
- **File upload/storage:** Audio uploaded to local filesystem (`data/private-audio/` by default), dataset to `data/private-dataset/`; no encryption at rest, no S3, no signed URLs. Filenames sanitized for storage but original names stored in DB.
- **Authorization:** Ownership checks exist for analysis read/play/report/delete; admin/contributor role checks exist for protected APIs. Frontend also guards routes by role.
- **Input validation:** Pydantic schemas, extension/signature/size/duration checks for audio, dataset metadata validation, CSV formula-safe export, review/license/attribution checks.
- **CORS:** Fixed local-origin allowlist from settings; methods restricted.
- **Operational hardening missing:** No HTTPS termination config in repo, no Docker/NGINX, no centralized audit for all actions, no malware scanning, no encryption key management, no dependency scanning workflow.
- **Supply chain / runtime:** No CI workflow in repo; `workers/` empty placeholder.

### Missing automated tests / integration gaps
- No frontend automated tests (unit/integration/e2e). No Playwright/Cypress config.
- No CI pipeline (`.github/workflows` absent).
- Backend tests exist for auth/backend/audio/activity/learning/operations/report (49 passed, 1 skipped total), but gaps remain: no tests for real browser flows, no load/perf tests, no S3/encryption/queue tests (features absent), limited tests for report PDF visual content, no tests for admin UI, no tests for rate-limit bypass/distributed behavior, no migration-from-empty-DB CI test.
- Frontend-backend integration is mostly wired for implemented phases; browser E2E still pending (not executed).

## Phase 10.1 Update (2026-12-09, local)

Evidence (actual, this session): `pytest tests/test_phase10.py -q` => 5 passed. Full backend `pytest -q` with `AUTH_TEST_POSTGRES=1` and PostgreSQL bin on PATH => 54 passed, 1 skipped. `npm.cmd run build` (frontend) => PASS. `pip check` => no broken requirements. `alembic heads/current` => `0005_workspace_operations (head)`. Browser E2E/manual PDF layout inspection not run (no browser automation tool available).

| Requirement | Status (after 10.1) | Evidence | Remaining limitation |
|---|---|---|---|
| 4. Batch audio upload | Complete (demo scope) | `frontend/src/Workspace.jsx` supports multi-select + drag/drop batch, per-file validation/progress/status, partial failures preserved; backend upload endpoint reused per file; UI limits (10 files, 2 concurrent). | No single multipart multi-file API endpoint; no resumable uploads; batch orchestration is frontend-driven. |
| 6. Mel-spectrogram, log-mel, MFCC, chroma, spectral contrast | Complete (visualization/extraction scope) | `audio/features.py` extracts requested features via Librosa from decoded 16k mono audio; stored in analysis preview and rendered in `frontend/src/Analysis.jsx`. | Features are for display/analysis metadata, not fed into AST model; no feature-export API beyond analysis detail; no augmentation-time feature pipeline. |
| 7. Audio augmentation | Complete (offline utilities) | `audio/augmentation.py` implements noise addition, time stretch, pitch shift, simple reverb, SpecAugment spectrogram masking; returns copies. | Not wired into training pipeline; no model training/evaluation; no accuracy claim. |
| 22. Upload rate limiting | Complete (process-local) | `RequestRateLimiter` configurable limits added for upload/predict/report in `backend/config.py`, `backend/main.py`, `backend/audio_api.py`; per-user+per-IP checks; 429 with Retry-After; prediction concurrency semaphore. Tests in `tests/test_phase10.py`. | Process-local only (not shared across processes/instances); no Redis/distributed limiter; no trusted-proxy IP policy. |
| 31. Accessibility and responsive design | Partial (unchanged) | Existing responsive layout preserved; build passes. | No browser/E2E/manual accessibility audit performed this session. |

## Phase 10.2 Update (2026-12-09, local)

PostgreSQL-backed regression with real audio enabled returned **61 passed, 1 skipped in 72.68 s**. A Celery worker using the in-memory test broker processed the sitar sample at a score of **0.9354** in **3,951.0 ms**. The optional live Redis test was skipped because this Windows host had no Redis service, Docker, or installed WSL environment. PostgreSQL lease expiry and stale-worker fencing were tested. A Linux prefork worker interruption and Redis-backed delivery still require live verification. The frontend production build, `pip check`, and `alembic check` passed. The configured database is at `0006_prediction_jobs (head)`.

## Phase 10.3 Update (2026-12-09, local)

The PostgreSQL-backed suite with ONNX and real audio enabled returned **70 passed, 1 skipped in 119.74 s**. The skipped test requires a live Redis broker. The Celery test worker with an in-memory broker ran ONNX on the real sitar recording and returned **0.9354** in **4,833.3 ms**. The frontend production build and `pip check` passed. Alembic remained at `0006_prediction_jobs (head)` with no schema drift. See the [performance report](PERFORMANCE_REPORT.md) for parity, memory, and the unmet 30-second latency target.

## Phase 10.4 Update (2026-12-09, local)

Deployment configuration and startup instructions are in [DEPLOYMENT.md](DEPLOYMENT.md). Standalone Compose v2.40.3 accepted the configuration and both NGINX vhosts passed native syntax checks. The Windows launchers returned HTTP 200 from the backend health and database endpoints and from the frontend, including a deep link. PostgreSQL regression with real audio and ONNX returned **70 passed, 1 skipped in 176.81 s**. The frontend build, npm dependency tree, `pip check`, Alembic head check and schema consistency check passed. This host had no Docker engine, WSL distribution, or live Redis service. Container builds and startup, live queue checks, hosted CI, and public deployment remain unverified.

## Phase 10.5 Update (2026-12-09, local)

**The Windows synchronous demo is ready.** Playwright verified desktop and
mobile user, contributor and admin workflows using isolated test records.
Both real-audio PDF layouts were reviewed visually, and the PostgreSQL
regression including real audio and ONNX finished with **71 passed and 1
skipped**. The skip requires live Redis. Frontend build, dependencies,
Alembic head `0006_prediction_jobs`, and Git candidate checks passed.
See the [final project report](FINAL_PROJECT_REPORT.md) for evidence and the
[demo guide](DEMO_GUIDE.md) for startup and walkthrough.

## Status Legend
- **Complete:** Implemented and verified with available evidence.
- **Partial:** Implemented in part; missing required scope or production-hardening.
- **Missing:** Not implemented in repository.
- **Deferred:** Intentionally postponed per roadmap/project decisions.

## A. Essential for Today's Working Demo

| Requirement | Status | Implementation evidence | Verification evidence | Known limitations | Priority | Estimated implementation effort |
|---|---|---|---|---|---|---|
| 1. JWT authentication and OAuth2 integration | Partial | JWT access/refresh tokens, Argon2 passwords, session revocation, auth routes (`backend/security.py`, `backend/auth.py`, `backend/auth_schemas.py`, `backend/models.py`, frontend `src/api.js`, `src/auth.jsx`, `src/Account.jsx`). README states OAuth2 integration pending. | Prior Phase 6/7 manual flows documented in progress; backend test suite passed in session: 49 passed, 1 skipped. | **OAuth2 not implemented.** JWT is local only; no social/provider login; in-memory token storage; refresh flow is custom. | High | OAuth2: 1-2 days |
| 2. Admin, contributor and user permissions | Complete (demo scope) | Role enum/model (`backend/models.py`), role checks (`backend/admin.py`, `backend/auth.py`), admin/contributor APIs, frontend role guards/nav (`frontend/src/auth.jsx`, `src/main.jsx`, `src/Operations.jsx`, `src/Dataset.jsx`). | `tests/test_operations.py` passed (role/ownership checks for dataset/admin). Full suite 49 passed, 1 skipped. | No fine-grained permissions beyond roles; no audit for every action; role UI/browser E2E not run. | High | 0.5 day polish |
| 3. Audio upload and microphone recording | Complete | Upload and validation API, React file picker and MediaRecorder. | Real sitar and rain uploaded in Edge, and a MediaRecorder recording from Edge's simulated input was analyzed. | Microphone permission and a secure browser origin or loopback are required. Uploads are non-resumable. | High | Done |
| 4. Batch audio upload | Complete (demo scope) | The workspace dispatches independent uploads and predictions for multiple selected files. | Edge produced independent analyzed sitar and unknown rain results in one batch. | The API accepts one file per request. No resumable uploads. | Medium | Done |
| 5. Audio preprocessing and segmentation | Complete | Decode/validate/mono16k/trim/preview/silence checks (`audio/preprocessing.py`); windowed scoring (`ml/pretrained.py`, `ml/activity.py`). | Phase 3/4/5 verified in progress; report/audio tests pass; real demo PDFs generated from decoded/previewed audio. | Fixed windows (4s/2s stride), CPU-oriented, no speaker/source separation. | High | Done |
| 6. Mel-spectrogram, log-mel, MFCC, chroma and spectral contrast | Complete (visualization scope) | Librosa features persisted with preview data and displayed on analysis detail. | Playwright and the desktop screenshot verified all five visualizations. | Dedicated feature export and training-time feature processing are outside the current scope. | Medium | Done |
| 7. Audio augmentation | Complete (offline utilities) | `audio/augmentation.py` implements noise, time stretch, pitch shift, simple reverb and SpecAugment. | Phase 10.1 and final regression tests passed. | Training integration remains deferred. | Low (demo) / High (training) | Training follow-up |
| 8. Pretrained model inference | Complete | Distil-AST AudioSet inference (`ml/pretrained.py`, `ml/predict.py`), model metadata in report/registry. | Phase 2/4/5 verification in docs/progress; real sitar demo report generated with detected sitar score 0.9354. | CPU-only; first-run download; limited labels. | High | Done |
| 9. Single-label and multi-label recognition | Partial | Independent sigmoid scores per label and top-K ranking (`ml/pretrained.py`); timeline aggregates detected supported instruments. | Code + prior phase verification; report shows top-K/confidence scores. | UI/API centered on supported-label detections; no calibrated multi-label training/evaluation; only 3 supported direct instrument labels. | Medium | 1-2 days (product semantics) |
| 10. Unknown instrument rejection | Complete (threshold-based) | Thresholded supported-label detection returns `unknown` when no supported instrument meets threshold (`ml/pretrained.py`, UI/report handling). | Real unknown report generated (`data/demo/rain-unknown-report.pdf`, status unknown). | Threshold-based open-set rejection only; not a trained unknown-class detector. | High | Done |
| 11. Instrument activity timeline | Complete | Windowed segments/timeline/dominant/families (`ml/activity.py`), stored in prediction JSON, shown in UI and PDF. | Phase 5 verified in progress; report tests pass; sample PDFs include timeline/empty timeline handling. | Approximate fixed windows; overlap handling limited to max-score per span. | High | Done |
| 12. Waveform and synchronized playback | Complete | Waveform preview + WaveSurfer playback/seek (`frontend/src/Analysis.jsx`, `backend/audio_api.py` audio endpoint). | Phase 6 manual verification documented; no automated browser E2E this session. | Playback uses generated WAV endpoint; browser E2E not rerun. | High | 0.5 day for E2E |
| 13. Instrument library and multilingual lessons | Complete | Learning content/models/API/seed/UI (`backend/learning_*`, `frontend/src/Learning.jsx`, migration 0004). | Phase 7 verified in progress; tests include learning; build passed. | Content is curated/static; not CMS-driven. | Medium | Done |
| 14. Audio quiz and quiz history | Complete | Quiz start/submit/history/audio endpoints and UI (`backend/learning_api.py`, `frontend/src/Learning.jsx`). | Phase 7 verified in progress; learning tests in suite. | No adaptive quiz; browser E2E not rerun. | Medium | Done |
| 15. PDF analysis report | Complete | Owner-only PDF from saved results and browser download. | Real sitar and rain PDFs downloaded and visually inspected. A regression checks the saved Top-K and literal filename. | PDF accessibility tagging remains open. | High | Done |
| 16. Dataset management and contributor review | Complete (demo scope) | Dataset submission/review/export/audit (`backend/dataset_api.py`, `backend/operations_api.py`, models/migration 0005, frontend Dataset/Operations). | `tests/test_operations.py` passed; build passed. | No bulk moderation UI, no external storage, no malware scanning. | High | 0.5-1 day polish |
| 17. Model version registry and usage analytics | Partial | Model registry table/seed/API/UI (`0005`, `backend/models.py`, `backend/operations_api.py`, `frontend/src/Operations.jsx`); overview analytics from DB. | Admin overview/models endpoints tested indirectly by operations tests; full suite passed. | Registry is mostly static seeded entry; no real training/version lifecycle, no accuracy/F1 metrics, analytics are basic counts/timings. | Medium | 1-2 days |
| 20. Encrypted audio storage | Missing | Audio/dataset stored as local files (`data/private-audio`, `data/private-dataset`); no encryption library/use. | Code inspection only. | At-rest encryption absent; relies on local filesystem permissions. | High (production) | 1-2 days |
| 21. AWS S3 and signed URLs | Missing | No AWS SDK/S3/signed URL code. Local file responses only. | Code inspection only. | No cloud object storage, no signed URL expiry/access model. | High (production) | 1-2 days |
| 22. Upload rate limiting | Implemented | Redis atomically enforces per-user and per-client IP limits for upload, predict and report. Production requires Redis configuration. | PostgreSQL suite covered development limits and fail-closed Redis connection failure. | Live Redis test pending. Configure trusted proxy handling at deployment. | High | Live verification pending |
| 31. Accessibility and responsive design | Partial | Responsive layouts and labeled controls. | Playwright verified a desktop analysis workspace and a 390 px mobile library/navigation flow. | Formal WCAG and screen-reader testing and PDF tagging remain open. | Medium | Further accessibility testing |
| 32. Dataset licensing and artist attribution | Complete (demo workflow) | Submission requires source URL/artist/license/description; review checks license/attribution; CSV export includes metadata. | `tests/test_operations.py` covers approval/license/attribution rules. | Legal review/process not automated; license list fixed. | High | Done |
| 33. Data privacy and recording deletion | Partial | Private owner-only access for analyses/audio/report; delete endpoint removes DB row and file (`backend/audio_api.py`). Dataset audio private. | Existing tests cover ownership patterns; full suite passed. | No full account deletion/export workflow, no retention policy, no encrypted storage, no audit of data-access events. | High | 1-2 days |

## B. Production Deployment Requirements

| Requirement | Status | Implementation evidence | Verification evidence | Known limitations | Priority | Estimated implementation effort |
|---|---|---|---|---|---|---|
| 18. Celery and Redis asynchronous processing | Implemented | `workers/`, `backend/job_api.py` and migration `0006` provide durable jobs, Redis dispatch, a Celery worker, retries and recovery. | PostgreSQL suite, concurrent uploads, duplicate prevention, interruption recovery and real inference through a Celery test worker. | Live Redis delivery and Linux prefork checks pending. | High | Live verification pending |
| 19. Processing queue monitoring | Implemented | Admin API and dashboard show persisted statuses, processing durations, actual worker inspection and audited retry. | Admin API tests and frontend production build passed. | Live worker inspection requires Redis and a running worker. | Medium | Live verification pending |
| 23. ONNX inference optimization | Implemented | Revision-pinned FP32 export, configurable ORT CPU session reuse, original AST extraction, bounded PyTorch fallback, API and Celery integration. | See [performance report](PERFORMANCE_REPORT.md). | GPU and quantized execution remain unevaluated. | Medium | Done |
| 24. Under 3 seconds inference for 30-second audio | Not met | Best measured CPU configuration used ONNX, eight threads and four windows per batch. | Warm end-to-end p50 7,935 ms and p95 8,029 ms. Model-forward p50 6,395 ms. | Results apply to this host and recording. | Medium | Further optimization or hardware evaluation |
| 25. Docker and Docker Compose | Configured | Three Dockerfiles and `compose.yaml` define the app, NGINX, migration, model setup, dispatcher, PostgreSQL and Redis services. | Compose v2.40.3 config and Compose Specification validation passed. | Image builds and container runtime pending. | High | Live verification pending |
| 26. NGINX configuration | Configured | Gateway proxy and SPA server, upload limit, security headers and HTTPS guidance. | Both configs passed native `nginx -t`. | Container proxy and public TLS pending. | Medium | Live verification pending |
| 27. GitHub Actions CI/CD | CI configured | `.github/workflows/ci.yml` covers PostgreSQL regression, fresh migrations, dependency verification, frontend build and deployment syntax. | YAML parsed and corresponding native checks passed. | Hosted CI and deployment automation remain open. | High | Hosted CI verification pending |
| 28. AWS EC2 deployment | Guidance written | [Deployment guide](DEPLOYMENT.md) describes host, encrypted storage, networking and TLS. | Documentation reviewed locally. | No EC2 resources or actual deployment. | Medium | Deployment pending |
| 29. MLflow tracking | Missing | No MLflow dependency/code. | Repo search found none. | No experiment tracking. | Low (demo) | 1 day |
| 30. Prometheus and Grafana monitoring | Missing | No Prometheus/Grafana instrumentation/config. | Repo search found none. | No metrics/alerts/dashboards. | Medium | 1-2 days |

## C. Deferred Dataset and Model Training Requirements

| Requirement | Status | Implementation evidence | Verification evidence | Known limitations | Priority | Estimated implementation effort |
|---|---|---|---|---|---|---|
| 34. Custom dataset collection and labelling | Deferred / Partial foundation | Dataset submission/review workflow exists (Phase 8), but not a full labeled training-dataset collection/labelling pipeline. | Operations tests pass; no dataset labeling workflow/training set export for ML. | No labeling schema/tooling, no train/val/test splits, no annotator workflow. | Deferred | 3-7 days |
| 35. CNN baseline training | Deferred | No training scripts/pipeline; pretrained model used. `ml/` has inference only. | Progress marks custom dataset/CNN/fine-tuning deferred. | No baseline metrics/artifacts. | Deferred | 2-4 days |
| 36. AST fine-tuning | Deferred | No fine-tuning script/config/tracking. | Progress/docs state deferred. | No domain-adapted model. | Deferred | 3-7 days |
| 37. Accuracy, macro-F1 and confusion matrix | Missing / Deferred | No evaluation report/artifacts; report explicitly states scores are confidence, not accuracy. | Code/docs inspection; no metrics files. | No measured accuracy/F1/confusion matrix for target dataset. | Deferred | 1-2 days (after dataset) |
| 38. Final documentation and demo preparation | Complete (Windows demo) | `FINAL_PROJECT_REPORT.md`, `DEMO_GUIDE.md`, deployment guide and Windows launchers. | Local Playwright, PDF visual review, security checks, full regression and frontend build passed. | Production verification remains open. | High (demo day) | Done |

## Priority / Readiness Summary

### A. Essential for today's working demo (focus)
The local Windows demo covers accounts and roles, single and batch upload,
microphone capture, inference and timeline, feature visualization, learning
and quizzes, PDF reports, dataset review and admin operations. OAuth2,
external SMTP, formal accessibility coverage and production data protections
remain open.

### B. Production deployment requirements
Outstanding production work includes container and live queue verification, public TLS, hosted CI, EC2 deployment, encryption, S3/signed URLs, the latency target, MLflow, and Prometheus/Grafana.

### C. Deferred dataset/model training requirements
Explicitly deferred/incomplete: custom labeled dataset pipeline, CNN baseline, AST fine-tuning, accuracy/macro-F1/confusion matrix. Current system is pretrained-inference/demo-oriented.

## Frontend / Backend Integration Issues (inspection)
- Frontend expects existing API routes that are present (auth, analysis, learning, contributor/admin operations, report). Build passes.
- `RequireAuth` supports role/roles; `/contribute` allows admin+contributor; `/admin` admin-only.
- Phase 10.5 Playwright verified authenticated downloads, role navigation and end-to-end dataset review.
- **Potential issue:** No frontend error boundary/global retry for chunk-load failures beyond route-level states.
- **Potential issue:** Axios timeout is 120s globally; good for inference but may mask hangs; no cancel UI for long requests.

## Missing/High-Value Tests (recommended next)
- Backend and deployment: live Redis/Celery and Linux worker restart tests, hosted migration job, public HTTPS and backup restore rehearsal.
- Frontend: persistent CI browser coverage, formal accessibility checks, and verification on physical mobile devices and microphones.

## Audit Conclusion
Deployment preparation has local regression and configuration verification. Outstanding production work includes container and live Redis verification, Linux worker interruption testing, hosted CI, public TLS and EC2 deployment, OAuth2, cloud storage and encryption, observability, the latency target, and the deferred dataset, training and evaluation pipeline.
