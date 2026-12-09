# AI-Based Traditional Music Instrument Recognition

This project identifies supported musical instruments from audio recordings. The Week 1 backend foundation is complete. The demo now prioritizes pretrained inference, with custom dataset collection, CNN training, and fine-tuning deferred until the application is working.

## Deployment

For the local walkthrough and verification record, see the
[demo guide](DEMO_GUIDE.md) and [final project report](FINAL_PROJECT_REPORT.md).

Use the [deployment guide](DEPLOYMENT.md) for the native Windows launchers
and the Linux Docker Compose stack. Compose serves the built React
application and API through NGINX at `http://127.0.0.1:8080`, with
PostgreSQL 17, Redis, Celery and private storage on the container host.
It uses a separate `.env.compose` and separate volumes. The guide covers
migrations, admin bootstrap, the pinned model cache, backup and restore,
HTTPS, and preparing an EC2 host.

## Planned stack

React.js, Vite, and Material UI for the frontend. FastAPI for the backend, PostgreSQL for the database, PyTorch for machine learning, Librosa and FFmpeg for audio processing, and Celery and Redis for background tasks.

## Folders

| Folder | Purpose |
| --- | --- |
| `.git/` | Local Git history and settings. |
| `.venv/` | A local Python environment that keeps the project's packages separate. |
| `frontend/` | The user interface. |
| `backend/` | The FastAPI application and API routes. |
| `database/` | PostgreSQL schema and migration files. |
| `ml/` | Code for training, evaluating, and running models. |
| `audio/` | Code for preparing and processing recordings. |
| `workers/` | Background jobs for Celery and Redis. |
| `data/` | Local recordings and datasets. Git ignores the contents except for the placeholder. |
| `tests/` | Automated project checks. |
| `docs/` | Project notes and technical documentation. |

## Files

| File | Purpose |
| --- | --- |
| `.gitignore` | Tells Git to skip local environments, secrets, generated output, datasets, and model files. |
| `README.md` | Introduces the project and explains its layout and setup. |
| `AGENTS.md` | Records the rules contributors and agents follow. |
| `PROJECT_PROGRESS.md` | Tracks completed work and upcoming roadmap phases. |
| `.gitkeep` | An empty placeholder that lets Git track a folder before it contains project files. |

## Verify Python on Windows

Use PowerShell from the project root. The first command creates the virtual environment on a fresh checkout. The other commands use its Python directly.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip --version
```

## Run the backend on Windows

Run these commands in PowerShell using the existing virtual environment.

```powershell
Set-Location D:\Music_Instrument_AI
$env:Path = "C:\Program Files\PostgreSQL\17\bin;$env:Path"
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

| URL | Purpose |
| --- | --- |
| http://127.0.0.1:8000/ | Project welcome message. |
| http://127.0.0.1:8000/health | Reports whether the API is responding. |
| http://127.0.0.1:8000/health/db | Runs a read-only PostgreSQL check and returns HTTP 200 on success or 503 if the database is unavailable. |
| http://127.0.0.1:8000/docs | Swagger UI for trying the endpoints in a browser. |
| http://127.0.0.1:8000/openapi.json | OpenAPI description of the endpoints. |

The defaults allow requests from the local Vite frontend at `http://localhost:5173` and `http://127.0.0.1:5173`. To customize the settings, copy `.env.example` to `.env` in the project root and edit it. Supply `CORS_ORIGINS` as a JSON array of origins. Environment variables take precedence over values in `.env`.

## Connect to local PostgreSQL

The PowerShell startup commands add PostgreSQL 17's `bin` folder to the current shell so psycopg can load the installed PostgreSQL client library. If PostgreSQL is installed elsewhere, use its actual `bin` path.

From the project root, create a local `.env` only if one does not already exist, then open it for editing.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set `DB_USER` and `DB_PASSWORD` to the credentials for your existing PostgreSQL role. The defaults are `DB_HOST=localhost`, `DB_PORT=5432`, and `DB_NAME=music_instrument_db`. Put quotes around a value containing spaces or a comment character. Keep credentials in the ignored `.env` file.

Restart the backend after saving. In a second PowerShell window, run the read-only check.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/db
```

A healthy connection returns `{"status":"ok"}`. An unavailable or unconfigured database returns HTTP 503 with `{"detail":"Database unavailable"}`. The API's own `/health` endpoint stays available.

Alembic reads connection settings from the same environment. From the project root, run `.\.venv\Scripts\python.exe -m alembic upgrade head` to apply pending migrations and `.\.venv\Scripts\python.exe -m alembic current` to check the database revision.

## Registration and authentication

Set `JWT_SECRET` in the ignored local `.env` to a random signing key of at least 32 bytes. This PowerShell command creates one if the effective setting is blank. It assumes the local `.env` already exists with database credentials.

```powershell
.\.venv\Scripts\python.exe -c "from secrets import token_urlsafe; from dotenv import set_key; from backend.config import Settings; Settings().jwt_secret.get_secret_value() or set_key('.env', 'JWT_SECRET', token_urlsafe(48))"
```

Apply the migration and restart the backend. The endpoints are available at `http://127.0.0.1:8000/api/auth` and can be tried through Swagger at `/docs`.

| Endpoint | Request | Successful response |
| --- | --- | --- |
| `POST /api/auth/register` | `{"full_name":"Asha Rao","email":"asha@example.com","password":"example-long-passphrase"}` | HTTP 201 with the user profile, role `user`, and `is_verified: false`. |
| `POST /api/auth/login` | `{"email":"asha@example.com","password":"example-long-passphrase"}` | HTTP 200 with `{"access_token":"…","refresh_token":"…","token_type":"bearer"}`. |
| `POST /api/auth/refresh` | `{"refresh_token":"<current refresh token>"}` | HTTP 200 with a new token pair. Replace the previously stored refresh token. |
| `POST /api/auth/logout` | `{"refresh_token":"<current refresh token>"}` | HTTP 204 with an empty body. The session's tokens are revoked. |
| `GET /api/auth/me` | Header `Authorization: Bearer <access token>` | HTTP 200 with the signed-in user's profile. |

Registration requires a valid email and a password of 12–128 characters. Duplicate emails are case-insensitive and return HTTP 409. Invalid fields, including a supplied role, return HTTP 422. Passwords are stored as Argon2id hashes.

Access tokens expire after at most 15 minutes. Login starts a seven-day session, and refresh rotates the token within that original lifetime. Reusing a rotated refresh token revokes the whole session. An invalid, expired, or revoked token returns HTTP 401. Login allows five requests per client IP per minute in each running API process and returns HTTP 429 with `Retry-After` when that limit is reached.



## Phase 10.1 functional/security updates (verified local)

- **Batch audio upload (frontend):** Dashboard supports multiple file selection and drag-and-drop. Each file is validated independently (same format/size/duration rules), uploaded and analyzed independently with per-file progress/status, and partial failures do not remove successful analyses. UI batch limit is 10 files with max 2 concurrent analyses.
- **Feature extraction:** `audio/features.py` extracts Mel-spectrogram, Log-Mel spectrogram, MFCC, chroma, and spectral contrast (Librosa) from already-decoded 16 kHz mono audio. Features are stored in analysis preview JSON (on upload; computed once for older rows on detail read) and rendered in the analysis detail UI. This does not change the pretrained AST inference input.
- **Augmentation utilities (offline/future training only):** `audio/augmentation.py` provides noise addition, time stretching, pitch shifting, simple reverb, and SpecAugment-style masking. It does not modify original recordings, is not used in live inference, and makes no accuracy claim.
- **Security limits:** Configurable upload, predict, and report limits apply per user and client IP. Phase 10.2 shares these limits across API instances when Redis is configured. Synchronous development still uses `MAX_CONCURRENT_PREDICTIONS` for local concurrency.

## Background prediction (Phase 10.2)

`POST /api/predict` returns **202** with the job ID and a `Location` header
when background predictions are enabled. A repeat request for an active
analysis returns the same job. Completed analyses return **200** with the
cached prediction. The route runs synchronously in the default development
configuration. Upload decoding and feature extraction still run during upload.

| Endpoint | Access and behavior |
| --- | --- |
| `GET /api/jobs/{id}` | Owner only. Returns queued, processing, completed, or failed, plus the actual stage, attempt, and recorded duration. |
| `GET /api/analysis/{id}` | Owner only. Includes the latest job and any committed prediction. |
| `GET /api/admin/jobs` | Admin only. Includes PostgreSQL counts, the latest 50 jobs, measured successful durations, and live Celery worker replies. |
| `POST /api/admin/jobs/{id}/retry` | Admin only. Retries the latest failed job for an unfinished analysis and records an audit event. |

The dispatcher publishes committed PostgreSQL jobs to Redis. A database
partial unique index allows one live job per analysis. Worker leases and
execution IDs prevent duplicate deliveries and interrupted workers from
overwriting a newer run. File/model I/O failures and interruption get up to
three execution attempts with backoff. The Linux prefork worker uses the
configured prediction deadline for its soft limit. By default, the soft limit
is 900 seconds, the hard limit is 930 seconds, and the recovery lease expires
after 960 seconds. An unavailable
broker leaves committed work queued for redispatch. The model continues to
load once per worker process and the AST threshold remains 0.5.

When `REDIS_URL` is configured, Redis atomically enforces upload, prediction,
and PDF report limits across instances. Limits return **429** with
`Retry-After`. Redis unavailability returns **503** for these routes.
`APP_ENVIRONMENT=production` requires Redis configuration. Set the same
`QUEUE_NAMESPACE` on the API, dispatcher and worker. Use an isolated, private
Redis service, preferably with TLS and auth. Configure trusted proxy addresses
at the application server if deploying behind a reverse proxy.

### Native Windows development

Use the existing PostgreSQL and model setup. Keep `BACKGROUND_PREDICTIONS=false`
in the local `.env` for synchronous development. Set `APP_ENVIRONMENT=development`
and leave `REDIS_URL` unset if Redis is unavailable.

```powershell
Set-Location D:\Music_Instrument_AI
$env:Path = "C:\Program Files\PostgreSQL\17\bin;$env:Path"
.\.venv\Scripts\python.exe -m pip install "celery[redis]==5.7.0" "redis==8.2.0"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Production worker on Linux

Use a Linux host or Linux container for the worker. WSL2 with an installed
Linux distribution is also an option for local async development. The API,
dispatcher, and worker need the same PostgreSQL database and Redis namespace.
Mount the same private upload storage on the API and worker, and configure
`AUDIO_STORAGE_DIR` to the mount's path in each environment. Install the model
dependencies using the existing setup above in the Linux virtual environment.
Set `APP_ENVIRONMENT=production`, `BACKGROUND_PREDICTIONS=true`, and
`REDIS_URL` in the protected service environment. Run the dispatcher and worker
in separate persistent service processes from the repository root.

```bash
./.venv/bin/python -m alembic upgrade head
./.venv/bin/python -m workers.dispatcher
```

```bash
./.venv/bin/python -m celery -A workers.entrypoint:app worker --pool=prefork --concurrency=1 --loglevel=INFO
```

Native Windows is outside Celery's supported worker platforms. Use the Linux
prefork worker for enforced execution time limits. A worker may appear as
unresponsive when it does not answer the short admin probe. Job states remain
readable from PostgreSQL. To exercise a real broker in the regression suite,
set `TEST_REDIS_URL` to a disposable Redis service and enable
`AUTH_TEST_POSTGRES=1` and `AUDIO_TEST_REAL=1`.

## Workspace operations (Phase 8)

Contributor and admin roles can open **Contributor workspace** (`/contribute`) to submit documented audio with instrument, recording type, public source URL, artist/creator, license, and description. Files use the same configured format, size and duration checks as analysis uploads and are stored under the Git-ignored private dataset directory (`DATASET_STORAGE_DIR`, default `data/private-dataset/`). Duplicate audio is rejected by SHA-256 hash.

Admins use **Admin dashboard** (`/admin`) for real database-backed overview metrics (users, analyses, detections, processing status, daily activity/registrations, dataset class distribution), user role/status management, dataset review, model registry, and audit log. Review requires license and attribution verification before approval; rejection requires feedback. Admins cannot review their own submission. Approved metadata can be exported as CSV (`GET /api/admin/dataset/export`); export values are CSV-formula-safe.

| Operations API | Access |
| --- | --- |
| `POST /api/contributor/submissions` | Contributor/admin. Multipart `file` + `metadata` JSON. |
| `GET /api/contributor/submissions` | Contributor/admin. Own submissions and review status. |
| `GET /api/contributor/submissions/{id}/audio` | Owner or admin. Private WAV playback. |
| `GET /api/admin/overview` | Admin. Real analytics counts and trends. |
| `GET /api/admin/dataset` | Admin. Filter by instrument/contributor/type/status. |
| `POST /api/admin/dataset/{id}/review` | Admin. Approve/reject with verification/feedback. |
| `GET /api/admin/dataset/export` | Admin. Approved metadata CSV + audit event. |
| `GET /api/admin/models` | Admin. Model registry and measured timing metrics. |
| `GET /api/admin/audit?limit=20&offset=0` | Admin. Audit log. |

## Create the first admin

Run these commands in an interactive PowerShell window from the project root. The CLI asks for a new account email and prompts for the password with input hidden. It refuses to run once an admin exists and refuses to take over an existing account.

```powershell
Set-Location D:\Music_Instrument_AI
$env:Path = "C:\Program Files\PostgreSQL\17\bin;$env:Path"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m backend.create_admin
```

Sign in through `POST /api/auth/login` and send `Authorization: Bearer <access token>` to protected routes.

| Endpoint | Access and request |
| --- | --- |
| `GET /api/admin/users?limit=50&offset=0` | Admin only. Lists profiles with pagination. |
| `PATCH /api/admin/users/{user_id}/role` | Admin only. Example body `{"role":"contributor"}`. Valid values are `admin`, `contributor`, and `user`. |
| `PATCH /api/admin/users/{user_id}/status` | Admin only. Send `{"is_active":false}` to disable an account or `{"is_active":true}` to enable it. |
| `GET /api/access/contributor` | Contributor or admin. Returns the current role. |

The API checks current roles and account status on the server. Role changes and deactivation revoke existing sessions. Re-enabling an account requires a fresh login. Attempts to demote or deactivate the last active admin return HTTP 409.

## Email verification and password reset

| Endpoint | Request and response |
| --- | --- |
| `POST /api/auth/request-verification` | Send `{"email":"asha@example.com"}`. Returns a generic HTTP 202. |
| `POST /api/auth/verify-email` | Send `{"token":"<emailed code>"}`. Returns HTTP 204 and marks the email as verified. |
| `POST /api/auth/forgot-password` | Send `{"email":"asha@example.com"}`. Returns the same generic HTTP 202. |
| `POST /api/auth/reset-password` | Send `{"token":"<emailed code>","new_password":"new-example-passphrase"}`. Returns HTTP 204 and revokes all existing sessions. |

Verification codes expire after 30 minutes and reset codes after 15 minutes. Codes are single-use and the database stores only their hashes. An invalid, expired, or used code returns HTTP 400. Email requests are limited by IP and address, and code submissions by IP. Each limit allows five attempts per minute per API process. Registration starts with `is_verified=false`. Verification updates the account flag and ordinary sign-in remains available before verification.

Email delivery defaults to `MAIL_MODE=disabled`. For local testing, set `MAIL_MODE=local` in `.env`, restart the API, and read the delivered code from the newest `.eml` file in the ignored `.local-mail/` directory. Use test addresses and treat these files as sensitive. API responses never include the codes.

For SMTP, set `MAIL_MODE=smtp`, `SMTP_HOST`, `SMTP_PORT`, and `SMTP_FROM`. Set `SMTP_USER` and `SMTP_PASSWORD` locally if the server requires authentication. The default uses STARTTLS on port 587. Set `SMTP_USE_SSL=true` and your provider’s TLS port for implicit TLS.

OAuth2 integration and delivery verification with a production SMTP provider remain pending.

## Run pretrained audio inference on Windows

Use the existing Python 3.13.3 virtual environment from the project root.
Install the CPU PyTorch wheel first, then the remaining inference dependencies.

```powershell
.\.venv\Scripts\python.exe -m pip install 'torch==2.15.0+cpu' --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r ml\requirements.txt
.\.venv\Scripts\python.exe -m ml.predict path\to\recording.wav --top-k 5 --threshold 0.5
```

The first run downloads the pinned checkpoint to the Git-ignored
`data/pretrained/` directory. Pass multiple paths to reuse one loaded model
in the same process. The CLI analyzes the first 10.24 seconds and reports
top-K AudioSet labels with sigmoid scores, supported instruments above the
threshold, and timings for loading, preprocessing, and the forward pass.
The Python entry point is `ml.pretrained.predict(path, top_k=5, threshold=0.5)`.

The model directly supports sitar, tabla, and violin. When no supported
label reaches the threshold, the result is `unknown`. See the
[compatibility report](docs/pretrained-compatibility.md) for the nine
unsupported targets, model details, and verification results.

### ONNX Runtime inference (Phase 10.3)

Install the inference requirements above, then export from the project root.

```powershell
.\.venv\Scripts\python.exe -m ml.export_onnx
.\.venv\Scripts\python.exe -m ml.predict data\demo\sitar.ogg --backend onnx --no-fallback
.\.venv\Scripts\python.exe -m ml.benchmark --backend onnx --seconds 30
```

The exporter validates the FP32 graph and writes it under
`data/pretrained/onnx/<checkpoint-revision>/`, which Git ignores. Put that
artifact and the pinned AST configuration and extractor files in each worker's
cache. The exporter uses the original PyTorch checkpoint, and the API and
Celery worker use the same AST feature extractor with either backend.

Set `INFERENCE_BACKEND=onnx` in the API and worker environments and restart
them to opt in. `ONNX_FALLBACK=true` allows one PyTorch fallback when ONNX
cannot initialize or execute. With fallback disabled those errors fail the
prediction. The default remains `pytorch`. Configure ONNX CPU threads, window
batch size, and graph optimization with `ONNX_THREADS`, `ONNX_BATCH_SIZE`,
and `ONNX_OPTIMIZE`. Each worker process loads its own session lazily and
reuses it. The first prediction pays the initialization cost.

New predictions expose `inference_backend` plus separate decode, feature,
forward, and postprocessing times. Saved predictions retain their original
results. For local real-audio parity and Celery verification, export the
artifact, set `ONNX_TEST_REAL=1` along with the real-audio and PostgreSQL test
flags, then run the regression suite below. See the
[performance report](PERFORMANCE_REPORT.md) for timings and parity evidence.

## Upload and predict in Swagger

Install both `backend/requirements.txt` and the pretrained inference
dependencies above. Apply `alembic upgrade head` using the project
virtual environment, then start the backend. The backend detects FFmpeg
through `imageio-ffmpeg`, which includes a Windows executable. To use
another installation, set `IMAGEIO_FFMPEG_EXE` to its executable path.

Open `http://127.0.0.1:8000/docs`. Sign in via `POST /api/auth/login`,
then use **Authorize** and paste the access token.

| Endpoint | Request and response |
| --- | --- |
| `POST /api/audio/upload` | Use the multipart field `file`. Returns HTTP 201 with the upload ID, audio format, size, duration and preprocessing time. |
| `POST /api/predict` | Send `{"upload_id":"<upload ID>","top_k":5}`. Returns HTTP 202 with the job when background processing is enabled, or HTTP 200 with the saved or synchronous result. Top K can be 1–50. |
| `GET /api/analysis/{analysis_id}` | Use the same ID. Returns the preview and any saved prediction. |
| `GET /api/analysis/history` | Lists your uploads newest first, including pending predictions. Supports `limit` (1–100) and `offset`. |
| `DELETE /api/analysis/{analysis_id}` | Deletes your analysis and its local audio. Returns HTTP 204. |
| `GET /api/analysis/{analysis_id}/report` | Authenticated owner only. Returns a downloadable PDF report (`application/pdf`) generated from the saved prediction (no re-inference). Returns 409 if prediction is missing. |

The decoder supports WAV, MP3, FLAC, M4A, WebM, Ogg and browser MP4 with an
audio track. Use a matching filename extension. Uploads default to
**100 MiB and 600 seconds** of decoded audio. Set `AUDIO_MAX_UPLOAD_MIB`
and `AUDIO_MAX_DURATION_SECONDS` in `.env` or `.env.compose` to change limits.
The backend now accepts configured long-audio limits (up to 3600 seconds and
500 MiB) for local/controlled deployments; keep lower values for public demos.
`GET /api/audio/limits` exposes the active limits and UI time budgets
without credentials, so the analysis and contributor instructions follow the
backend configuration. Oversized or over-duration uploads return 413.
Unsupported extensions return 415. Empty, silent, corrupt or
extension-mismatched recordings return 422. Records belonging to another
account return 404. Uploaded files use server-generated names in the
Git-ignored `data/private-audio/` directory. Set `AUDIO_STORAGE_DIR` to
override it with another directory writable by the backend.

Previews include up to 512 min/max waveform pairs, a base64 PNG with 64
Mel bands, and absolute timestamps for overlapping four-second segments.
The preview covers the entire recording, including quiet edges. Long-recording
visualizations aggregate feature frames from bounded chunks and keep the full
time span. Private playback streams 16 kHz WAV, and WaveSurfer uses the saved
peaks for long recordings. The model receives original-level 16 kHz mono. It
evaluates four-second windows in bounded batches
on a two-second stride using AST's checkpoint-specific features, padding
and normalization. The last window can be shorter and its timestamp ends
at the duration of the decoded recording. Recording-level scores are the
maximum observed sigmoid score per label across the scored windows. Results
include supported and unsupported classes, the pinned model revision, and
processing time. The decision threshold stays at 0.5 for each instrument
independently. Report waveforms and timelines use the full recording clock.

The Windows launcher still uses synchronous prediction. Leave its request
open while inference runs. `AUDIO_PREDICTION_TIMEOUT_SECONDS` defaults to
900 seconds and accepts 180-7200. Synchronous inference checks the deadline
between model batches. For production, enable `BACKGROUND_PREDICTIONS` and
configure Redis, the dispatcher and the Celery worker. The UI reports real
job stages and the results remain accessible from history. At the proxy,
NGINX admits a 101 MiB multipart envelope and FastAPI enforces the exact
configured file limit. Full recordings are rejected when over the duration
limit instead of yielding a partial analysis. For long audio, analysis is
windowed (same 4s/2s AST windows) so full recordings can be processed, but
processing time and memory/CPU cost grow with duration; prefer background
mode and a higher timeout for long files.

Both prediction and detail responses include `prediction.activity`:

- `segments` contains the original scored windows with start/end times,
  top-K scores, all three supported target scores, and detected instruments.
  A silent window is marked `unknown` with reason `silence` and has no model scores.
- `timeline` merges consecutive positive windows for each instrument and
  reports the peak score and number of contributing segments. Times are
  approximate detection windows. Unknown windows interrupt a detection run.
- `dominant_instrument` ranks detections by score-weighted active time. In
  overlaps, the highest score counts once for each time span. The value is
  null when no instrument reaches the threshold.
- `families` summarizes detected targets by strings or percussion, using
  the same overlap-aware activity measures.

Timeline data is saved in the existing prediction JSON. Older results
remain readable with `activity: null`. Submit the same upload ID to
`POST /api/predict` to compute and save its timeline.

## Start Raga Studio on Windows

Use the existing PostgreSQL settings and Python environment. On a fresh
checkout, install the backend and pretrained inference dependencies above
before applying the migrations. The frontend was verified with Node.js 24.

Backend PowerShell window:

```powershell
Set-Location D:\Music_Instrument_AI
$env:Path = "C:\Program Files\PostgreSQL\17\bin;$env:Path"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Frontend PowerShell window:

```powershell
Set-Location D:\Music_Instrument_AI\frontend
npm.cmd ci
$env:VITE_API_URL = 'http://127.0.0.1:8000'
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open the [frontend](http://127.0.0.1:5173) or the
[backend API docs](http://127.0.0.1:8000/docs). Run `npm.cmd run build`
in `frontend/` to produce `frontend/dist/`. Set `VITE_API_URL` before
building if deploying the API elsewhere. It is a public build setting.
Set backend `CORS_ORIGINS` to the chosen frontend origin when using a
different host or port.

Raga Studio keeps access and refresh tokens in memory. You will sign in
again after reloading or closing the tab. Requests in one tab share a
single refresh operation. Email verification and password reset require an
enabled backend mail mode. Microphone recording requires browser permission
and a secure context such as localhost or HTTPS.

The detail page fetches playback from the owner-only
`GET /api/analysis/{analysis_id}/audio` endpoint, which returns a private
16 kHz mono WAV. The browser downloads this bounded WAV for WaveSurfer
playback and seeks. Timeline highlights follow the player position.
The admin dashboard shows real user, analysis, dataset, model-registry, audit, and job data. Contributors and admins can submit documented recordings from the Contributor workspace. Admins review submissions and export approved metadata as CSV. The detail page can download an authenticated PDF from saved prediction data, including waveform, spectrogram, timeline, model metadata, and model limitations.

## Learning library and quiz

Apply the learning migration, then seed the library and prepare the optional
licensed media from the project root. The seed is safe to rerun and preserves
quiz attempts. Add `--fetch-media` on the first setup or when retrying missing
media. It reuses available Phase 2 recordings and saves prepared files in
Git-ignored `data/learning-media/`.

```powershell
Set-Location D:\Music_Instrument_AI
$env:Path = "C:\Program Files\PostgreSQL\17\bin;$env:Path"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m backend.seed_learning --fetch-media
```

Open **Learning** after signing in. Use search, family filters and the
content-language selector to explore all 12 instruments in English, Tamil
or Hindi. Educational coverage is separate from model coverage. The analysis
model still has direct labels only for sitar, tabla and violin.

Each quiz covers all 12 instruments using audio when an eligible sample
is available and written clues otherwise. Quiz language is set at the start.
Scores, correct choices and explanations appear after submission. Attempts
remain in quiz history, while unsubmitted selections are held in the current
page. Instrument descriptions and source credits are visible in each lesson.
The app records media creators, licenses, source links and preparation changes
in the [media manifest](backend/learning_media.py). Some examples contain
background music and are reserved for lesson playback. With the full media
set present, all 12 lessons have images and 11 have audio. Veena and
nadaswaram have accompanied recordings for lessons. Their quiz questions
use written clues, as does shehnai, which has no verified audio in this set.
Lesson references
include [The Met](https://www.metmuseum.org/essays/musical-instruments-of-the-indian-subcontinent),
[CBSE](https://www.cbse.gov.in/cbsenew/ebooks/Module_9.pdf), and
[CCRT](https://ccrtindia.gov.in/wp-content/uploads/2024/02/Annexure-A-SYA-Scheme.pdf).

| Learning API | Purpose |
| --- | --- |
| `GET /api/learning/instruments` | Search by `q`, filter by `family`, and select `language=en\|ta\|hi`. |
| `GET /api/learning/instruments/{slug}` | Retrieve translated content, sources, and available audio. |
| `POST /api/learning/quizzes` | Start an owned attempt with `{"language":"en"}`. |
| `GET /api/learning/quizzes/{attempt_id}` | Read questions or review a completed attempt. |
| `GET /api/learning/quizzes/{attempt_id}/audio/{question_id}` | Play the audio for an owned quiz question. |
| `POST /api/learning/quizzes/{attempt_id}/submit` | Send `{"answers":{"<question ID>":0}}` with one zero-based option index per question. The server validates and scores it. |
| `GET /api/learning/quizzes/history` | List the signed-in user's attempts. |

## Run tests

Run the automated tests from the project root in a PowerShell session with the PostgreSQL `bin` folder on its path.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

To run the full suite with PostgreSQL-backed auth tests, set `AUTH_TEST_POSTGRES=1` for the test process. The configured role needs permission to create schemas in the local database. Each auth test applies the migrations to an isolated schema and rolls it back afterward.

```powershell
$env:AUTH_TEST_POSTGRES = '1'
try {
    .\.venv\Scripts\python.exe -m pytest -q
} finally {
    Remove-Item Env:AUTH_TEST_POSTGRES
}
```

Set `AUDIO_TEST_REAL=1` to include the local checkpoint and real-format
test. It uses `data/demo/sitar.ogg` from the
[compatibility report](docs/pretrained-compatibility.md) and makes
temporary format conversions for the authenticated upload API.
