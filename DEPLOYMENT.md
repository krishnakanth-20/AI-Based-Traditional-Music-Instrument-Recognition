# Deploy Raga Studio

Use native Windows for synchronous development or Docker Compose on a Linux
container host for background processing. Both use the same application and
pinned AST model. Compose has its own PostgreSQL and storage volumes, separate
from the existing native installation.

## Native Windows

Use the existing Python 3.13 environment, PostgreSQL 17 installation, and Node
24 LTS. Keep the existing ignored `.env`. Check its PostgreSQL settings and
JWT signing key. Leave `REDIS_URL` unset for development without Redis.
The backend launcher selects synchronous development mode for its process.

From PowerShell, run any missing setup steps once.

```powershell
Set-Location D:\Music_Instrument_AI
$env:Path = "C:\Program Files\PostgreSQL\17\bin;$env:Path"
.\.venv\Scripts\python.exe -m pip install 'torch==2.15.0+cpu' --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r ml\requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m backend.seed_learning
Push-Location frontend
npm.cmd ci
Pop-Location
```

Run the launchers in separate PowerShell terminals. Stop either with Ctrl+C.
Confirm the batch-job prompt if npm displays one.
Pass `-PostgresBin` to the backend launcher if PostgreSQL is installed elsewhere.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-Backend.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-Frontend.ps1
```

Frontend: `http://127.0.0.1:5173`. API: `http://127.0.0.1:8000`.
Swagger: `http://127.0.0.1:8000/docs`. Use `VITE_API_URL` in
`frontend/.env.local` if the local API uses a different address. Update
backend `CORS_ORIGINS` if the frontend uses a different origin.

## Neon PostgreSQL

Use the direct connection string from the existing Neon project's **Connect**
dialog for migrations. Keep it in the ignored `.env.cloud` file. Preserve the
SSL and channel-binding options supplied by Neon. A placeholder looks like
the following. [Neon connection security](https://neon.com/docs/connect/connect-securely)

```dotenv
DATABASE_URL=postgresql://YOUR_ROLE:YOUR_ENCODED_PASSWORD@ep-your-endpoint.region.aws.neon.tech/YOUR_DATABASE?sslmode=require&channel_binding=require
```

A nonempty `DATABASE_URL` takes precedence over the split `DB_*` settings
and uses SQLAlchemy's `postgresql+psycopg` dialect. On Windows, the existing
PostgreSQL client libraries must still be on the path. Use a separate
configured `JWT_SECRET` in `.env.cloud` before starting a cloud-connected
API. The cloud file replaces `.env` as the dotenv source for that process.
Set any other required cloud settings in the cloud file or process
environment. Process variables retain their normal precedence.

In a dedicated PowerShell terminal, select the cloud file and verify it
before running schema writes. The preflight requires a Neon endpoint,
negotiated TLS, a successful `SELECT 1`, and a Neon server marker in the
public schema. Alembic repeats those checks on its migration connection.
The seed command verifies the target and revision and writes only the
existing lesson, translation, quiz, and catalog attribution data.

```powershell
Set-Location D:\Music_Instrument_AI
$env:Path = "C:\Program Files\PostgreSQL\17\bin;$env:Path"
$env:RAGA_ENV_FILE = '.env.cloud'
try {
    .\.venv\Scripts\python.exe -m backend.neon check
    if ($LASTEXITCODE -ne 0) { throw 'Neon target check failed.' }
    .\.venv\Scripts\python.exe -m alembic upgrade 0006_prediction_jobs
    if ($LASTEXITCODE -ne 0) { throw 'Neon migration failed.' }
    .\.venv\Scripts\python.exe -m alembic current --check-heads
    if ($LASTEXITCODE -ne 0) { throw 'Neon revision check failed.' }
    .\.venv\Scripts\python.exe -m alembic check
    if ($LASTEXITCODE -ne 0) { throw 'Neon schema check failed.' }
    .\.venv\Scripts\python.exe -m backend.neon seed
    if ($LASTEXITCODE -ne 0) { throw 'Neon catalog seed failed.' }
    .\.venv\Scripts\python.exe -m backend.neon check
} finally {
    Remove-Item Env:RAGA_ENV_FILE
}
```

If the endpoint fails to resolve, compare the direct host in the ignored
file with the project's Connect dialog and verify that your system DNS can
resolve it. Keep connection strings and credentials out of terminal output
and support messages. To start the cloud-connected API after setup, select
the same file in a dedicated terminal and run the existing Uvicorn command.
Use a local or otherwise disposable database with the cloud selector
cleared for regression tests.

## Docker Compose

Use an x86-64 Linux container engine with BuildKit and Docker Compose v2
(2.17 or newer for service build contexts). From the repository root, copy
`.env.compose.example` to `.env.compose` if it does not exist. Fill the
four required values in a local editor with distinct generated secrets.
Use at least 32 random bytes, hex encoded, for `REDIS_PASSWORD`. On Linux,
restrict the file to the operator with `chmod 600 .env.compose`. Keep the
existing native `.env` separate. Operators with Docker access can inspect
container environment variables, so restrict access to the Docker daemon
and use quiet configuration validation.

```sh
docker compose --env-file .env.compose config --quiet
docker compose --env-file .env.compose build backend worker frontend
docker compose --env-file .env.compose up -d --no-build
docker compose --env-file .env.compose ps -a
curl --fail http://127.0.0.1:8080/health/db
```

The default gateway is `http://127.0.0.1:8080`. It serves the SPA and
same-origin `/api/` routes. Native Swagger remains available at the Windows
API address. Watch `migrate` and `model-setup` for successful one-shot exits
and check worker health. Compose starts dependent services when their health
or success conditions are satisfied. The API can accept and persist jobs
while a worker is starting. The dispatcher delivers them when the broker
and worker are ready. [Docker Compose startup order](https://docs.docker.com/compose/how-tos/startup-order/)

The application database role owns the application database and has no
cluster-wide administrative privileges. The PostgreSQL initialization script
runs only on a fresh volume. Changing a password in the Compose env file
does not rotate passwords in an initialized database. Rotate PostgreSQL
roles explicitly with an interactive `psql` session. Only the gateway
publishes a host port. Keep PostgreSQL, Redis, the worker, and the API on
the internal service networks. The gateway replaces incoming forwarding
headers, and the API trusts forwarding headers only from the gateway's
configured address. For subnet conflicts, change `RAGA_PROXY_SUBNET` and
`RAGA_PROXY_IP` together. [PostgreSQL official image initialization](https://hub.docker.com/_/postgres)

### Migrations, admin account and model

The startup migration service applies Alembic revisions and seeds the lesson
catalog. For an upgrade, back up first, stop application writes, build new
images, run the migrations explicitly, and recreate the application services.
The first-admin command prompts interactively for a password. Use the admin UI
for role changes once an admin exists.

```sh
docker compose --env-file .env.compose run --rm migrate
docker compose --env-file .env.compose exec backend alembic current --check-heads
docker compose --env-file .env.compose exec backend alembic check
docker compose --env-file .env.compose exec backend python -m backend.create_admin
docker compose --env-file .env.compose exec backend python -m backend.seed_learning --fetch-media
```

On native Windows the equivalent first-admin command is
`.\.venv\Scripts\python.exe -m backend.create_admin`. The optional media seed
downloads the licensed lesson images and recordings into the dedicated volume.
Configure SMTP in `.env.compose` if verification and password reset should
deliver email. A local mail outbox volume is available for development.

`model-setup` downloads the pinned Bookbot Distil AST checkpoint to the shared
model cache. Runtime services read that cache with Hugging Face offline mode
enabled. The pinned weights are never baked into an image. To prepare the
cache explicitly, run the one-shot setup service. For ONNX, set
`INFERENCE_BACKEND=onnx` in `.env.compose` before setup, then recreate the
API and worker using the updated configuration. PyTorch is the default.

```sh
docker compose --env-file .env.compose run --rm model-setup
docker compose --env-file .env.compose up -d backend worker dispatcher nginx
```

The native preparation commands are
`.\.venv\Scripts\python.exe -m ml.prepare_model --backend pytorch`
and, for the optional export,
`.\.venv\Scripts\python.exe -m ml.prepare_model --backend onnx`.

### Backup and restore

Back up PostgreSQL and both private audio volumes together. Include lesson
media if you want to restore it without fetching again. The checkpoint
cache can be rebuilt. Redis is the broker and rate-limit store. PostgreSQL
holds authoritative job states and the dispatcher can republish queued jobs.
Store encrypted backups off-host and protect them as private recordings and
account data. [Docker volumes](https://docs.docker.com/engine/storage/volumes/)

From Bash on the Compose host, pause traffic and the queue. Keep the internal
API running for the file archive and pause any direct operator writes.

```sh
umask 077
mkdir -p data/deployment-backup
backup_dir=$(mktemp -d data/deployment-backup/raga-XXXXXXXX)
docker compose --env-file .env.compose stop nginx dispatcher worker
docker compose --env-file .env.compose exec -T postgres pg_dump -U postgres -Fc raga_studio > "$backup_dir/raga-db.dump"
docker compose --env-file .env.compose exec -T backend tar -C /app/data -czf - private-audio private-dataset learning-media > "$backup_dir/raga-media.tar.gz"
docker compose --env-file .env.compose start worker dispatcher nginx
```

Restore into a **new Compose project** with fresh volumes and its own filled
`.env.restore` copied from the example. Use a unique project name. If testing
beside the original stack, use a different gateway port, proxy subnet, and
proxy address in the restore env file. Run from Bash, with `backup_dir`
pointing to the chosen backup directory.

```sh
docker compose -p raga-restore --env-file .env.restore up -d --wait postgres
docker compose -p raga-restore --env-file .env.restore exec -T postgres pg_restore -U postgres --exit-on-error -d raga_studio < "$backup_dir/raga-db.dump"
docker compose -p raga-restore --env-file .env.restore run --rm --no-deps -T backend \
  tar --no-same-owner -C /app/data -xzf - < "$backup_dir/raga-media.tar.gz"
docker compose -p raga-restore --env-file .env.restore up -d
```

Confirm account login, analysis playback, queue status and lesson assets before
redirecting traffic. To move an existing native installation, make a separate
PostgreSQL dump and preserve the private audio/dataset paths and filenames
when copying their files into the new volumes. Check that the restored data
is owned by the Compose application role. Keep the original database and
recordings until the new stack has been verified.

### Production HTTPS and AWS EC2

For a public deployment use a DNS name and trusted TLS certificate. HTTPS is
required for microphone capture on remote browsers. To terminate TLS in the
Compose gateway, copy `deploy/nginx/gateway.conf` to an operator-managed
config, replace `listen 8080;` with `listen 8080 ssl;`, use the real
`server_name`, and configure `ssl_certificate`, `ssl_certificate_key` and
`ssl_protocols TLSv1.2 TLSv1.3;`. Mount the replacement config and certificate
directory read-only using a Compose override. Give only the NGINX UID the
necessary certificate key access. Set the host binding and port to the
intended HTTPS listener, for example `RAGA_HTTP_BIND=0.0.0.0` and
`RAGA_HTTP_PORT=443`. Change the gateway health check in the override to
`https://127.0.0.1:8080/health/edge` with loopback certificate checking
disabled for that probe only. Validate with `nginx -t` and a real browser
before enabling HSTS at the TLS server. If using another trusted TLS proxy,
restrict direct gateway access and configure NGINX to accept the real client
IP and HTTPS scheme only from that proxy. [NGINX trusted proxy addresses](https://nginx.org/en/docs/http/ngx_http_realip_module.html)

For a future EC2 deployment, use an x86-64 Linux AMI and encrypted EBS for
the Docker volumes. Size CPU and memory for an API process, PostgreSQL,
Redis, and one prefork AST worker first. Check real workload measurements
before raising concurrency. Restrict the security group to HTTPS and to
HTTP only when needed for redirect or certificate issuance. Limit SSH to
operator IPs or use Systems Manager with a narrowly scoped instance role.
Deploy the Compose files, provide secrets through the host's protected
configuration, establish DNS and TLS, then verify persistence, recovery,
and real-audio jobs before accepting traffic. [AWS EC2 setup guide](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/EC2_GetStarted.html)

## Troubleshooting and verification

| Symptom | Check |
| --- | --- |
| PostgreSQL health is failing | Check `docker compose --env-file .env.compose logs postgres migrate`. Confirm the volume initialized with the expected role and that application credentials match. |
| Job stays queued | Check dispatcher, Redis, and worker logs and health. The worker waits for the model setup service. A broker outage intentionally fails closed for Redis-backed submission limits. |
| Model setup fails | Check cache permissions, network egress to Hugging Face, and available disk space. Inspect the model setup logs before rerunning it. |
| Browser gets 413 or microphone is unavailable | Use a file within the limits shown in the workspace. Defaults are 100 MiB and 600 seconds. Use HTTPS or loopback and allow browser microphone access. |
| API calls fail on native Windows | Check `/health/db`, the PostgreSQL client-library path, native `.env`, and the frontend API URL. |

GitHub Actions defines a PostgreSQL 17 regression and migration job, a clean
frontend build, dependency checks, and Compose and NGINX syntax checks. Real
audio and Redis-backed tests require the local licensed fixtures and a
disposable Redis service. With these available, set `AUTH_TEST_POSTGRES=1`,
`AUDIO_TEST_REAL=1`, `ONNX_TEST_REAL=1` when an ONNX export is ready, and
`TEST_REDIS_URL` to the test broker, then run `python -m pytest -q -rs`.
Long recordings can take several minutes on CPU. Keep
`AUDIO_MAX_DURATION_SECONDS`, `AUDIO_MAX_UPLOAD_MIB`, and
`AUDIO_PREDICTION_TIMEOUT_SECONDS` consistent across the API and Celery
services. The sample NGINX configuration allows the multipart overhead above
100 MiB and covers the longest supported prediction timeout. Match these
ceilings if an external load balancer or proxy is in the request path.

Use the [project progress log](PROJECT_PROGRESS.md) for the checks actually run.
