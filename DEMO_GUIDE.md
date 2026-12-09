# Raga Studio demo guide

## Start the Windows demo

Use the existing virtual environment, PostgreSQL 17, local `.env`, and
installed frontend dependencies. For setup, migrations, admin creation or
licensed lesson media, see the [deployment guide](DEPLOYMENT.md).

In the backend terminal:

```powershell
Set-Location D:\Music_Instrument_AI
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-Backend.ps1
```

In a separate frontend terminal:

```powershell
Set-Location D:\Music_Instrument_AI
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-Frontend.ps1
```

| Page or endpoint | URL |
| --- | --- |
| Raga Studio | `http://127.0.0.1:5173/` |
| Swagger | `http://127.0.0.1:8000/docs` |
| PostgreSQL health | `http://127.0.0.1:8000/health/db` |

## Licensed inputs

| File | Use in the demo | Credit |
| --- | --- | --- |
| `data/demo/sitar.ogg` | Supported sitar example and timeline | Sanath311, CC BY-SA 3.0 |
| `data/demo/rain.ogg` | Unknown/non-instrument example | Public-domain Wikimedia rain recording |
| `data/demo/violin.ogg` | Optional example of an unknown decision even for a supported label | Clngre, CC BY-SA 3.0 |
| `data/demo/tabla-loop.mp3` | Optional example of a supported label below threshold | MieliTietty, CC0 |

Use the [source and license manifest](docs/pretrained-compatibility.md) if
the local sample files are missing. Keep original credits on any distributed
excerpt. The app defaults to 100 MiB and 600 seconds per recording. The
workspace shows the configured limits. Use the short sitar clip for a quick
demo and allow several minutes for a full-length recording on CPU.

## User demonstration

1. Register a demo account and sign in. With `MAIL_MODE=local`, use the code
   in the configured local mail outbox to verify the address. The same local
   delivery mode can demonstrate password reset. Keep codes off screen.
2. Upload the sitar sample and select **Analyze 1 file**. Open the result,
   play its audio, seek the waveform, and show the approximate instrument
   timeline, feature plots, Top-K scores and 0.5 threshold.
3. Upload sitar and rain together to demonstrate independent processing.
   Open rain and show the unknown result. Point out that only sitar,
   tabla and violin have direct model labels.
4. Use **Record audio** to demonstrate capture if microphone permission is
   available. Open **Analysis history** and download a predicted item's PDF.
   Use a disposable demo analysis if demonstrating deletion.
5. Open **Learning**, show the library and language selector, play a licensed
   example, and complete the quiz. Open **Quiz history** to see the saved score.

## Contributor and admin demonstration

1. Use a separate contributor account. If needed, the administrator can grant
   the contributor role from **Admin dashboard → Users**. Sign the contributor
   in again after changing the role.
2. Submit a licensed recording in **Contributor workspace** with the
   artist, license, source URL and excerpt description. Use distinct files if
   demonstrating both review outcomes.
3. In the admin account, open **Dataset**, play the submission and verify
   attribution and licensing before approval. For a rejection, enter review
   feedback. Export the approved metadata CSV.
4. Show **Overview**, **Model registry**, **Audit log**, and **Prediction jobs**.
   In Windows synchronous mode the worker indicator should show that background
   processing is disabled. A live queue requires Redis and a supported Linux worker.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| API unavailable | Check the Windows backend terminal, PostgreSQL status and `/health/db`. |
| Codes do not arrive | Check the mail mode and configured outbox. Production SMTP needs provider setup. |
| Microphone capture fails | Use loopback or HTTPS and grant microphone permission. A local file is a reliable fallback for the demo. |
| First prediction is slow | Allow time for the first model load. Prepare the pinned cache in advance. |
| No positive detection | Try the credited sitar clip. Keep the 0.5 threshold. |
| Dataset submission is rejected as duplicate | Use a distinct credited recording or reviewed excerpt. |
| An admin or contributor tab is missing | Verify the account's role and sign in again after a role change. |
