# Raga Studio final project report

## Objective and scope

Raga Studio helps users explore instrument recordings, see when the model
detects a supported instrument, review evidence in an analysis report, and
practice recognition through a separate learning library. The pretrained
Bookbot Distil AST AudioSet checkpoint has direct labels for **sitar, tabla,
and violin** among the project targets. The learning library covers 12
instruments. Veena, sarod, bansuri, mridangam, harmonium, tanpura,
nadaswaram, shehnai, and santoor have no direct model labels.

## System architecture

- The React and Vite frontend provides the analysis workspace, accessible
  waveform controls, timelines, lesson and quiz views, and role-specific
  workspaces. Material UI, React Router, Axios and WaveSurfer.js support these
  screens. MediaRecorder supplies microphone input on a secure origin or
  loopback in a compatible browser.
- FastAPI, SQLAlchemy, PostgreSQL 17 and Alembic serve the application and
  persist accounts, historical analyses, jobs, learning and admin operations.
  Native Windows handles prediction synchronously. The Linux deployment
  can use a PostgreSQL-backed job lifecycle, a dispatcher, Celery workers,
  and a Redis broker and rate limiter.
- FFmpeg validates and decodes uploads to 16 kHz mono for inference. The
  original AST extractor feeds either PyTorch or the validated ONNX Runtime
  CPU export. File contents reside in private storage and the shared
  checkpoint cache is excluded from version control.
- Docker Compose defines the deployment, and NGINX serves the built SPA and
  reverse-proxies the same-origin API. GitHub Actions defines regression,
  dependency, migration, build and configuration checks.

## Completed application features

The workspace accepts single or batch file selections and microphone
recordings. Analyses expose waveform playback, Mel and derived audio-feature
plots, a timeline, top labels, per-label model scores, an unknown result when
appropriate, history and PDF export. The learning module provides an English,
Tamil and Hindi instrument library, source attributions, licensed examples
where available and scored quizzes with history. Contributors submit private
licensed samples. Admins review submissions, export approved metadata, manage
roles, review audit events and view the model registry and prediction job monitor.

## Database design

PostgreSQL stores users, auth sessions, one-time account tokens, uploaded
analysis metadata and prediction JSON, learning instruments and translations,
quiz questions and attempts, contributor submissions and reviews, audit events,
model-version metadata and prediction jobs. Job state changes and persisted
analysis results are coordinated in PostgreSQL. Prediction history is scoped
to the account. Media binaries stay in private filesystem storage. The
migration head is `0006_prediction_jobs`.

## API and inference

The `/api/auth` routes manage credentials and session lifecycle. Prediction
and analysis routes accept authenticated audio, return results or job IDs,
and enforce ownership for details, playback, report generation and deletion.
`/api/learning` provides lessons and authenticated quizzes. Contributor and
admin routes enforce server-side role checks for review, exports, metrics and
queue operations. [API routes and examples](README.md)

Audio is decoded with content and duration checks. Timeline inference scores
four-second windows with a two-second stride and applies independent sigmoid
thresholds at **0.5**. Scores and detections roll up into approximate activity
intervals and top model labels. If no supported class exceeds the threshold,
the result is unknown. PyTorch is the default. The pinned ONNX alternative
reuses a session and reports the backend used. The model score measures the
checkpoint's confidence for a label. Class-level accuracy is unmeasured.

## Security implementation

The application uses Argon2id password hashes, short-lived access JWTs,
rotating refresh tokens, revocable sessions and hashed single-use account
codes. Server-side authorization checks account status, role, and resource
ownership. Authenticated downloads protect recordings and reports. Upload
limits apply to bytes, duration, supported formats and decoded content.
Development uses local rate limits, and production Redis-backed limits fail
closed when the broker is unavailable. Git excludes local credentials,
private assets, test artifacts and generated weights.

## Performance benchmark

The Phase 10.3 CPU tests used the Intel Core i5-13450HX, public-domain jazz
violin audio and the pinned FP32 checkpoint. The fastest 30-second ONNX
configuration used eight threads and four windows per batch.

| Input | PyTorch warm p50 / p95 | ONNX warm p50 / p95 |
| --- | ---: | ---: |
| 5 s | 2.46 / 2.94 s | 2.35 / 2.60 s |
| 10 s | 3.78 / 4.07 s | 3.57 / 3.78 s |
| 30 s | 8.75 / 24.11 s | 7.94 / 8.03 s |

The tuned 30-second ONNX run reduced median end-to-end latency by 9.3%.
Model-forward p50 was 6.40 seconds. Warm peak RSS was 1,942 MiB for that ONNX
run and 631 MiB for the PyTorch comparison. The under-three-second target
remains open. Five reference recordings agreed across both engines on top-five
label order, threshold decisions and activity intervals. The maximum absolute
recording-level score difference was 0.00000161. [Benchmark methodology and results](PERFORMANCE_REPORT.md)

## Phase 10.5 verification

Both Windows startup scripts ran the app against an isolated PostgreSQL
schema, with separate test accounts, test mail, and media storage. Playwright
drove Microsoft Edge at a 1440-pixel desktop viewport and a 390-pixel mobile
viewport. The deletion check used a newly uploaded test analysis. Existing
user records and recordings were preserved.

| Area | Actual verification |
| --- | --- |
| Accounts | Sign-in redirect, registration, login, email verification through the local outbox, password reset, old-password denial, and user, contributor and admin route guards passed. |
| Analysis | A single sitar upload scored 0.9354 with an approximate 0–10 s activity interval. A sitar/rain batch produced two independent results and rain returned unknown. Waveform playback, feature plots, history, and isolated test deletion passed. Edge's simulated microphone exercised MediaRecorder and produced an analyzable upload. |
| Learning | The 12-instrument library, search, English/Tamil/Hindi selection, audio playback, quiz submission and history passed. The completed quiz had 12 questions, including nine audio questions. |
| Operations | A contributor submitted two licensed excerpts. An admin approved one, rejected the other and exported only approved metadata. The dashboard, model registry, audit log and jobs monitor passed. The jobs monitor reported disabled background processing in synchronous mode. |
| Security | Direct requests confirmed 401 for unauthenticated and invalid JWT requests, 403 for role escalation and restricted dataset operations, 404 for cross-account analysis, audio, PDF and deletion attempts, and 415/422 for invalid uploads. Local login throttling returned 429 with Retry-After. Isolated account records used Argon2id. Regression coverage included JWT validation, password policy, rate limits and Redis failure handling. |
| PDFs | Sitar and rain reports downloaded through Edge. Both final reports were rendered and visually reviewed across their two pages. |
| Regression | **71 passed, 0 failed, 1 skipped in 86.52 s** with PostgreSQL, real audio and ONNX enabled. The skip was the live Redis/Celery test. The existing Transformers Mel-filter warning appeared twice. |
| Build and schema | The frontend production build passed in 2.25 s. `pip check`, Alembic head check and schema consistency check passed. |

The verification found and fixed an ambiguous query that made the admin
dataset list return 503. It also fixed a cold Vite dependency reload that
cleared in-memory sessions on first navigation to an analysis, and restored
the requested Top-K in PDFs instead of showing all 527 stored scores. Report
filenames are rendered as literal text, timestamps are converted to UTC and
the spectrogram caption stays with the image. Pytest discovery is limited
to the project's tests so packages installed in ignored tool folders cannot
interfere.

The final Git candidate scan checked 114 files for configured
credential values and common key/token patterns without printing secrets.
Git ignore checks covered environment files, the mail outbox, private audio,
datasets, checkpoint weights, ONNX artifacts and verification data. The
reviewed candidate source is suitable to stage and commit. Git still has
no initial commit, so review the staged list as the first commit baseline.

## Deployment readiness and remaining requirements

Windows synchronous mode is the local demo path. Compose, NGINX and CI are
configured and have static checks. Full container startup, live Redis-backed
delivery, Linux prefork interruption, hosted CI, public HTTPS and EC2
deployment await compatible infrastructure. Production SMTP delivery also
awaits an external provider. The [deployment guide](DEPLOYMENT.md) describes
environment setup, migration, admin bootstrap, model cache, backups and restore.

Original requirements still open include OAuth2 provider sign-in, encrypted
audio storage and lifecycle, S3 and signed URLs, full account deletion and
data export, operational alerting with Prometheus/Grafana, MLflow tracking,
formal accessibility and screen-reader testing, and the latency target.
Dataset review and CSV sharing are implemented. A full labeled training
dataset, training/evaluation splits, CNN training, AST fine-tuning, calibrated
multi-label evaluation, and accuracy, macro-F1 and confusion matrices remain
deferred. Model lifecycle and usage analytics cover the current demo registry.
GPU and quantized inference, production deployment automation and security
testing on the target infrastructure remain future work.
