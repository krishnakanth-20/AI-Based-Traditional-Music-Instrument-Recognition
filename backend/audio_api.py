"""Authenticated uploads, inference, and recording history."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime
import logging
from pathlib import Path
from struct import pack
from time import perf_counter
from typing import Annotated, Literal
from uuid import UUID, uuid4
from anyio import fail_after
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect

from audio.preprocessing import RATE, AudioError, audio_format, audio_preview, decode_audio
from audio.prediction import run_prediction
from backend.job_api import JobStatus, latest_job, queue_job
from audio.features import extract_features
from backend.auth import DatabaseSession, current_user
from backend.models import AudioAnalysis, User
from ml.activity import MAX_SEGMENT_LABELS


router = APIRouter(prefix="/api", tags=["audio analysis"])
logger = logging.getLogger(__name__)
Owner = Annotated[User, Depends(current_user)]
MULTIPART_OVERHEAD = 64 * 1024
UPLOAD_RECEIVE_TIMEOUT_SECONDS = 180


class UploadLimit(MultiPartException):
    pass


class AnalysisSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    format: str
    size_bytes: int
    duration_seconds: float
    upload_processing_ms: float
    created_at: datetime
    predicted_at: datetime | None


class LabelScore(BaseModel):
    label: str
    score: float


class InstrumentScore(LabelScore):
    instrument: str


class Segment(BaseModel):
    start_seconds: float
    end_seconds: float


class SegmentPrediction(Segment):
    status: Literal["detected", "unknown"]
    reason: str | None
    top_k: list[LabelScore]
    target_scores: list[InstrumentScore]
    instruments: list[InstrumentScore]


class ActivityInterval(Segment):
    instrument: str
    peak_score: float
    segment_count: int


class ActivityMetrics(BaseModel):
    active_seconds: float
    score_seconds: float
    peak_score: float


class DominantInstrument(ActivityMetrics):
    instrument: str


class InstrumentFamily(ActivityMetrics):
    family: str
    instruments: list[str]


class Activity(BaseModel):
    window_seconds: int
    stride_seconds: int
    segments: list[SegmentPrediction]
    timeline: list[ActivityInterval]
    dominant_instrument: DominantInstrument | None
    families: list[InstrumentFamily]


class Prediction(BaseModel):
    model: str
    revision: str
    status: Literal["detected", "unknown"]
    reason: str | None
    instruments: list[InstrumentScore]
    top_k: list[LabelScore]
    supported_instruments: list[str]
    unsupported_instruments: list[str]
    threshold: float
    analyzed_seconds: float
    scored_windows: int
    processing_ms: float
    forward_ms: float | None
    model_load_ms: float
    preprocess_ms: float
    inference_backend: Literal["pytorch", "onnx"] | None = None
    decode_ms: float | None = None
    audio_preprocess_ms: float | None = None
    feature_extraction_ms: float | None = None
    postprocess_ms: float | None = None
    activity: Activity | None = None


class FeatureImage(BaseModel):
    image_png_base64: str
    shape: list[int]
    min: float
    max: float
    mean: float
    std: float


class MelFeature(FeatureImage):
    n_mels: int


class MfccFeature(FeatureImage):
    n_mfcc: int


class ChromaFeature(FeatureImage):
    n_chroma: int


class ContrastFeature(FeatureImage):
    bands: int


class AnalysisFeatures(BaseModel):
    sample_rate: int
    frame_hop_length: int
    n_fft: int
    mel_spectrogram: MelFeature
    log_mel_spectrogram: MelFeature
    mfcc: MfccFeature
    chroma: ChromaFeature
    spectral_contrast: ContrastFeature


class Preview(Segment):
    sample_rate: int
    waveform: list[tuple[float, float]]
    mel_spectrogram_png_base64: str
    segments: list[Segment]


class AnalysisDetail(AnalysisSummary):
    preview: Preview
    prediction: Prediction | None
    job: JobStatus | None = None
    features: AnalysisFeatures | None = None


class PredictRequest(BaseModel):
    upload_id: UUID
    top_k: int = Field(default=5, ge=1, le=MAX_SEGMENT_LABELS)


class AudioLimits(BaseModel):
    max_bytes: int
    max_duration_seconds: int
    upload_timeout_seconds: int
    prediction_timeout_seconds: int


@router.get("/audio/limits", response_model=AudioLimits)
def get_audio_limits(request: Request):
    settings = request.app.state.settings
    return AudioLimits(
        max_bytes=settings.audio_max_bytes,
        max_duration_seconds=settings.audio_max_duration_seconds,
        upload_timeout_seconds=UPLOAD_RECEIVE_TIMEOUT_SECONDS + 120,
        prediction_timeout_seconds=settings.audio_prediction_timeout_seconds + 90,
    )


def upload_size_error(settings):
    return HTTPException(413, f"Upload exceeds the {settings.audio_max_upload_mib} MiB limit")


async def limited_stream(request, max_multipart_bytes):
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > max_multipart_bytes:
            raise UploadLimit("Multipart request exceeds the upload limit")
        yield chunk


async def read_audio_form(request: Request, *, max_fields=0):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise HTTPException(415, "Upload a multipart/form-data file")
    settings = request.app.state.settings
    max_multipart_bytes = settings.audio_max_bytes + MULTIPART_OVERHEAD
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdecimal() and int(content_length) > max_multipart_bytes:
        raise upload_size_error(settings)
    try:
        with fail_after(UPLOAD_RECEIVE_TIMEOUT_SECONDS):
            return await MultiPartParser(
                request.headers, limited_stream(request, max_multipart_bytes),
                max_files=1, max_fields=max_fields, max_part_size=8192,
            ).parse()
    except UploadLimit as exc:
        raise upload_size_error(settings) from exc
    except TimeoutError as exc:
        raise HTTPException(408, "Audio upload took too long. Try again on a faster connection.") from exc
    except MultiPartException as exc:
        raise HTTPException(422, exc.message) from exc
    except ClientDisconnect as exc:
        raise HTTPException(400, "Upload disconnected before it completed") from exc


@asynccontextmanager
async def bounded_audio_form(request: Request, *, max_fields=0):
    slots = request.app.state.upload_slots
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Audio upload capacity is busy. Try again shortly.", headers={"Retry-After": "5"})
    try:
        form = await read_audio_form(request, max_fields=max_fields)
        try:
            yield form
        finally:
            await form.close()
    finally:
        slots.release()


def upload_filename(file):
    filename = Path((file.filename or "").replace("\\", "/")).name
    return "".join(character for character in filename if character.isprintable())


def unlink_upload(path):
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Unable to remove an audio storage file")


def storage_path(request, analysis_id):
    return request.app.state.settings.audio_storage_dir / f"{analysis_id.hex}.audio"


def process_upload(file, request, owner, db):
    started = perf_counter()
    settings = request.app.state.settings
    filename = upload_filename(file)
    try:
        format_name = audio_format(filename)
    except AudioError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    analysis_id = uuid4()
    path = storage_path(request, analysis_id)
    created = committed = False
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open("xb") as destination:
            created = True
            size = 0
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > settings.audio_max_bytes:
                    raise upload_size_error(settings)
                destination.write(chunk)
        samples = decode_audio(path, format_name, max_seconds=settings.audio_max_duration_seconds)
        preview = audio_preview(samples)
        try:
            preview["features"] = extract_features(samples, RATE)
        except Exception:
            logger.exception("Feature extraction failed for upload %s", analysis_id)
            preview["features"] = None
        row = AudioAnalysis(
            id=analysis_id, owner_id=owner.id, filename=filename[-255:],
            format=format_name, size_bytes=size, duration_seconds=len(samples) / RATE,
            preview=preview, upload_processing_ms=(perf_counter() - started) * 1000,
        )
        db.add(row)
        db.flush()
        response = AnalysisSummary.model_validate(row)
        db.commit()
        committed = True
        return response
    except AudioError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    except (OSError, ImportError) as exc:
        raise HTTPException(503, "Audio processing or storage is unavailable") from exc
    finally:
        if created and not committed:
            unlink_upload(path)


def check_rate(request: Request, limiter_name: str, owner: User) -> None:
    limiter = getattr(request.app.state, limiter_name)
    client = request.client.host if request.client else "unknown"
    limiter.check(f"user:{owner.id}", f"ip:{client}")


@router.post(
    "/audio/upload", status_code=201, response_model=AnalysisSummary,
    openapi_extra={"requestBody": {"required": True, "content": {"multipart/form-data": {
        "schema": {"type": "object", "required": ["file"], "properties": {
            "file": {"type": "string", "format": "binary"},
        }},
    }}}},
)
async def upload_audio(request: Request, owner: Owner, db: DatabaseSession):
    await run_in_threadpool(check_rate, request, "upload_limiter", owner)
    async with bounded_audio_form(request) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise HTTPException(422, "The multipart file field is required")
        return await run_in_threadpool(process_upload, file, request, owner, db)


def owned_analysis(db, owner, analysis_id, *, lock=False):
    query = select(AudioAnalysis).where(
        AudioAnalysis.id == analysis_id, AudioAnalysis.owner_id == owner.id
    )
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise HTTPException(404, "Analysis not found")
    return row


def ensure_features(row, request: Request, db) -> dict | None:
    preview = row.preview or {}
    features = preview.get("features")
    if features:
        return features
    slots = request.app.state.upload_slots
    if not slots.acquire(blocking=False):
        return None
    try:
        samples = decode_audio(
            storage_path(request, row.id), row.format,
            max_seconds=request.app.state.settings.audio_max_duration_seconds,
        )
        features = extract_features(samples, RATE)
    except Exception:
        logger.exception("Feature extraction failed for analysis %s", row.id)
        return None
    finally:
        slots.release()
    row.preview = {**preview, "features": features}
    db.add(row)
    db.commit()
    db.refresh(row)
    return features


def analysis_detail(row, top_k=None, *, features=None, job=None):
    result = row.prediction
    if result is not None:
        count = result["requested_top_k"] if top_k is None else top_k
        result = {**result, "top_k": result["top_k"][:count]}
        activity = result.get("activity")
        if activity is not None:
            result["activity"] = {
                **activity, "segments": [
                    {**segment, "top_k": segment["top_k"][:count]}
                    for segment in activity["segments"]
                ],
            }
    summary = AnalysisSummary.model_validate(row).model_dump()
    preview = row.preview or {}
    if features is None:
        features = preview.get("features")
    return AnalysisDetail(**summary, preview=preview, prediction=result, features=features, job=job)


@router.post("/predict", response_model=AnalysisDetail, responses={202: {"model": JobStatus}})
def predict_audio(body: PredictRequest, request: Request, owner: Owner, db: DatabaseSession):
    check_rate(request, "predict_limiter", owner)
    row = owned_analysis(db, owner, body.upload_id, lock=True)
    if row.prediction is not None and row.prediction.get("activity") is not None:
        return analysis_detail(row, body.top_k)
    active = latest_job(db, row.id, active_only=True)
    if active is not None or request.app.state.settings.background_predictions:
        job = active if active is not None else queue_job(db, row, body.top_k)
        acknowledgement = JobStatus.model_validate(job)
        db.commit()
        return JSONResponse(acknowledgement.model_dump(mode="json"), status_code=202, headers={
            "Location": f"/api/jobs/{acknowledgement.id}", "Cache-Control": "private, no-store",
        })
    slots = request.app.state.predict_slots
    if not slots.acquire(timeout=30):
        raise HTTPException(429, "Prediction capacity is busy. Try again shortly.", headers={"Retry-After": "5"})
    try:
        result = run_prediction(storage_path(request, row.id), row.format, body.top_k,
                                settings=request.app.state.settings)
    except AudioError as exc:
        row.prediction_failed_at = datetime.now(UTC)
        db.commit()
        raise HTTPException(exc.status, str(exc)) from exc
    except (ImportError, OSError, RuntimeError) as exc:
        logger.exception("Unable to run audio inference")
        row.prediction_failed_at = datetime.now(UTC)
        db.commit()
        raise HTTPException(503, "Audio inference is unavailable") from exc
    finally:
        slots.release()
    row.prediction = result
    row.predicted_at = datetime.now(UTC)
    row.prediction_failed_at = None
    detail = analysis_detail(row)
    db.commit()
    return detail


@router.get("/analysis/history", response_model=list[AnalysisSummary])
def history(
    owner: Owner, db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
):
    return list(db.scalars(
        select(AudioAnalysis).where(AudioAnalysis.owner_id == owner.id)
        .order_by(AudioAnalysis.created_at.desc(), AudioAnalysis.id.desc())
        .limit(limit).offset(offset)
    ))


@router.get("/analysis/{analysis_id}", response_model=AnalysisDetail)
def read_analysis(analysis_id: UUID, request: Request, owner: Owner, db: DatabaseSession):
    row = owned_analysis(db, owner, analysis_id)
    features = ensure_features(row, request, db)
    return analysis_detail(row, features=features, job=latest_job(db, row.id))


@router.get("/analysis/{analysis_id}/report", response_class=Response, responses={
    200: {"content": {"application/pdf": {}}, "description": "Downloadable PDF analysis report"},
    409: {"description": "Prediction not available yet"},
})
def download_report(analysis_id: UUID, request: Request, owner: Owner, db: DatabaseSession):
    check_rate(request, "report_limiter", owner)
    row = owned_analysis(db, owner, analysis_id)
    if row.prediction is None:
        raise HTTPException(409, "Run analysis before downloading a report")
    from backend.report import build_analysis_report

    pdf, filename = build_analysis_report(row)
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/analysis/{analysis_id}/audio", response_class=Response, responses={
    200: {"content": {"audio/wav": {}}, "description": "Private mono WAV playback"},
})
def play_analysis_audio(analysis_id: UUID, request: Request, owner: Owner, db: DatabaseSession):
    row = owned_analysis(db, owner, analysis_id)
    return private_audio_response(request, storage_path(request, row.id), row.format)


class PrivateAudioStream(StreamingResponse):
    def __init__(self, samples, slots):
        self._slots = slots
        size = len(samples) * 2

        def chunks():
            yield pack("<4sI4s4sIHHIIHH4sI", b"RIFF", size + 36, b"WAVE", b"fmt ",
                       16, 1, 1, RATE, RATE * 2, 2, 16, b"data", size)
            for start in range(0, len(samples), 65536):
                yield (samples[start:start + 65536].clip(-1, 1) * 32767).astype("<i2").tobytes()

        super().__init__(chunks(), media_type="audio/wav", headers={
            "Content-Length": str(size + 44), "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        })

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._slots.release()


def private_audio_response(request, path, audio_format_name):
    slots = request.app.state.playback_slots
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Audio playback capacity is busy. Try again shortly.", headers={"Retry-After": "5"})
    try:
        samples = decode_audio(path, audio_format_name, max_seconds=request.app.state.settings.audio_max_duration_seconds)
        return PrivateAudioStream(samples, slots)
    except FileNotFoundError as exc:
        slots.release()
        raise HTTPException(404, "Analysis audio not found") from exc
    except AudioError as exc:
        slots.release()
        raise HTTPException(exc.status, str(exc)) from exc
    except BaseException:
        slots.release()
        raise


@router.delete("/analysis/{analysis_id}", status_code=204)
def delete_analysis(analysis_id: UUID, request: Request, owner: Owner, db: DatabaseSession):
    row = owned_analysis(db, owner, analysis_id, lock=True)
    path = storage_path(request, row.id)
    staged = path.with_suffix(".deleting")
    try:
        path.rename(staged)
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise HTTPException(503, "Audio storage is unavailable") from exc
    try:
        db.delete(row)
        db.commit()
    except Exception:
        if staged.exists():
            staged.rename(path)
        raise
    unlink_upload(staged)
    return Response(status_code=204)
