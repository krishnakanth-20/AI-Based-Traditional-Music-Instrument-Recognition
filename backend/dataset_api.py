"""Private contributor uploads, review decisions, and approved metadata exports."""

from csv import DictWriter
from hashlib import sha256
from io import StringIO
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, HttpUrl, StrictBool, StringConstraints, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from audio.preprocessing import RATE, AudioError, audio_format, decode_audio
from backend.admin import AdminUser, ContributorUser, lock_admin_changes
from backend.audio_api import bounded_audio_form, private_audio_response, unlink_upload, upload_filename, upload_size_error
from backend.auth import DatabaseSession
from backend.models import AdminAuditEvent, DatasetReview, DatasetSubmission, Role, User

router = APIRouter(prefix="/api", tags=["dataset"])
InstrumentLabel = Literal[
    "sitar", "tabla", "veena", "sarod", "bansuri", "mridangam", "harmonium",
    "tanpura", "nadaswaram", "shehnai", "santoor", "violin",
]
RecordingType = Literal["solo", "ensemble"]
Status = Literal["pending", "approved", "rejected"]
License = Literal["CC0", "Public Domain", "CC BY 3.0", "CC BY 4.0", "CC BY-SA 3.0", "CC BY-SA 4.0"]
PageSize = Annotated[int, Query(ge=1, le=100)]
PageOffset = Annotated[int, Query(ge=0, le=1_000_000)]


class SubmissionMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")
    instrument: InstrumentLabel
    recording_type: RecordingType
    source_url: HttpUrl
    artist: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    license: License
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]

    @field_validator("source_url")
    @classmethod
    def public_source(cls, url):
        if url.username or url.password:
            raise ValueError("Use a public source URL without embedded credentials")
        return url


class ReviewDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approved", "rejected"]
    license_verified: StrictBool = False
    attribution_verified: StrictBool = False
    feedback: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


def dataset_path(request, submission_id):
    return request.app.state.settings.dataset_storage_dir / f"{submission_id.hex}.audio"


def duplicate_audio():
    return HTTPException(409, "An identical audio file has already been submitted")


def submission_data(row, review=None, contributor=None):
    data = {
        field: getattr(row, field) for field in (
            "id", "instrument", "recording_type", "source_url", "artist", "license", "description",
            "filename", "format", "size_bytes", "duration_seconds", "status", "created_at",
        )
    }
    data["review"] = None if review is None else {
        field: getattr(review, field) for field in (
            "decision", "feedback", "license_verified", "attribution_verified", "created_at",
        )
    }
    if contributor is not None:
        data["contributor"] = {"id": contributor.id, "name": contributor.full_name, "email": contributor.email}
    return data


def save_submission(file, metadata, request, owner, db):
    settings = request.app.state.settings
    filename = upload_filename(file)
    submission_id = uuid4()
    path = dataset_path(request, submission_id)
    created = committed = False
    digest = sha256()
    try:
        format_name = audio_format(filename)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open("xb") as destination:
            created = True
            size = 0
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > settings.audio_max_bytes:
                    raise upload_size_error(settings)
                digest.update(chunk)
                destination.write(chunk)
        file_hash = digest.hexdigest()
        if db.scalar(select(DatasetSubmission.id).where(DatasetSubmission.sha256 == file_hash)) is not None:
            raise duplicate_audio()
        samples = decode_audio(path, format_name, max_seconds=settings.audio_max_duration_seconds)
        row = DatasetSubmission(
            **metadata.model_dump(mode="json"), id=submission_id, owner_id=owner.id,
            filename=filename[-255:], format=format_name, sha256=file_hash, size_bytes=size,
            duration_seconds=len(samples) / RATE,
        )
        db.add(row)
        db.flush()
        response = submission_data(row)
        db.commit()
        committed = True
        return response
    except IntegrityError:
        db.rollback()
        if db.scalar(select(DatasetSubmission.id).where(DatasetSubmission.sha256 == file_hash)) is not None:
            raise duplicate_audio() from None
        raise
    except AudioError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    except (ImportError, OSError) as exc:
        raise HTTPException(503, "Dataset audio processing or storage is unavailable") from exc
    finally:
        if created and not committed:
            unlink_upload(path)


@router.post(
    "/contributor/submissions", status_code=201,
    openapi_extra={"requestBody": {"required": True, "content": {"multipart/form-data": {
        "schema": {"type": "object", "required": ["file", "metadata"], "properties": {
            "file": {"type": "string", "format": "binary"},
            "metadata": {"type": "string", "description": "JSON with instrument, recording_type, source_url, artist, license and description."},
        }},
    }}}},
)
async def upload_submission(request: Request, owner: ContributorUser, db: DatabaseSession):
    async with bounded_audio_form(request, max_fields=1) as form:
        file, raw = form.get("file"), form.get("metadata")
        if not isinstance(file, UploadFile) or not isinstance(raw, str):
            raise HTTPException(422, "Both file and metadata fields are required")
        try:
            metadata = SubmissionMetadata.model_validate_json(raw)
        except ValidationError as exc:
            raise HTTPException(422, exc.errors(include_input=False, include_context=False, include_url=False)) from exc
        return await run_in_threadpool(save_submission, file, metadata, request, owner, db)


def submissions_query():
    return select(DatasetSubmission, DatasetReview).outerjoin_from(
        DatasetSubmission, DatasetReview, DatasetReview.submission_id == DatasetSubmission.id
    )


def accessible_submission(db, actor, submission_id):
    query = submissions_query().where(DatasetSubmission.id == submission_id)
    if actor.role != Role.ADMIN:
        query = query.where(DatasetSubmission.owner_id == actor.id)
    result = db.execute(query).one_or_none()
    if result is None:
        raise HTTPException(404, "Submission not found")
    return result


@router.get("/contributor/submissions")
def my_submissions(owner: ContributorUser, db: DatabaseSession, limit: PageSize = 20, offset: PageOffset = 0):
    query = submissions_query().where(DatasetSubmission.owner_id == owner.id)
    return [submission_data(*row) for row in db.execute(
        query.order_by(DatasetSubmission.created_at.desc(), DatasetSubmission.id.desc()).limit(limit).offset(offset)
    )]


@router.get("/contributor/submissions/{submission_id}/audio", response_class=Response)
def submission_audio(submission_id: UUID, request: Request, actor: ContributorUser, db: DatabaseSession):
    row, _ = accessible_submission(db, actor, submission_id)
    return private_audio_response(request, dataset_path(request, row.id), row.format)


@router.get("/admin/dataset")
def list_dataset(
    _actor: AdminUser, db: DatabaseSession, instrument: InstrumentLabel | None = None,
    contributor: UUID | None = None, recording_type: RecordingType | None = None,
    status: Status | None = None, limit: PageSize = 20, offset: PageOffset = 0,
):
    query = submissions_query().add_columns(User).join_from(
        DatasetSubmission, User, User.id == DatasetSubmission.owner_id
    )
    for column, value in (
        (DatasetSubmission.instrument, instrument), (DatasetSubmission.owner_id, contributor),
        (DatasetSubmission.recording_type, recording_type), (DatasetSubmission.status, status),
    ):
        if value is not None:
            query = query.where(column == value)
    return [submission_data(*row) for row in db.execute(
        query.order_by(DatasetSubmission.created_at.desc(), DatasetSubmission.id.desc()).limit(limit).offset(offset)
    )]


@router.post("/admin/dataset/{submission_id}/review")
def review_submission(submission_id: UUID, body: ReviewDecision, actor: AdminUser, db: DatabaseSession):
    lock_admin_changes(db)
    db.refresh(actor)
    if not actor.is_active or actor.role != Role.ADMIN:
        raise HTTPException(403, "Insufficient permissions")
    row = db.get(DatasetSubmission, submission_id, with_for_update=True, populate_existing=True)
    if row is None:
        raise HTTPException(404, "Submission not found")
    if row.owner_id == actor.id:
        raise HTTPException(403, "An administrator cannot review their own submission")
    if row.status != "pending":
        raise HTTPException(409, "This submission has already been reviewed")
    if body.decision == "approved" and not (body.license_verified and body.attribution_verified):
        raise HTTPException(422, "Verify both the license and attribution before approving")
    if body.decision == "rejected" and not body.feedback:
        raise HTTPException(422, "Explain why the submission was rejected")
    review = DatasetReview(submission_id=row.id, reviewer_id=actor.id, **body.model_dump())
    row.status = body.decision
    db.add_all([review, AdminAuditEvent(actor_id=actor.id, target_id=row.id,
        action=f"dataset.{body.decision}", details={
            "license_verified": body.license_verified, "attribution_verified": body.attribution_verified,
        })])
    db.flush()
    response = submission_data(row, review, db.get(User, row.owner_id))
    db.commit()
    return response


def safe_csv(value):
    if isinstance(value, str) and (value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\r", "\n", "\t"))):
        return "'" + value
    return value


@router.get("/admin/dataset/export", response_class=Response)
def export_dataset(actor: AdminUser, db: DatabaseSession):
    fields = (
        "id", "instrument", "recording_type", "source_url", "artist", "license", "description",
        "format", "duration_seconds", "size_bytes", "sha256",
    )
    output = StringIO()
    writer = DictWriter(output, fieldnames=fields)
    writer.writeheader()
    approved = select(DatasetSubmission).join(DatasetReview).where(
        DatasetSubmission.status == "approved", DatasetReview.decision == "approved",
        DatasetReview.license_verified.is_(True), DatasetReview.attribution_verified.is_(True),
    ).order_by(DatasetSubmission.created_at, DatasetSubmission.id)
    count = 0
    for row in db.scalars(approved):
        writer.writerow({key: safe_csv(getattr(row, key)) for key in fields})
        count += 1
    db.add(AdminAuditEvent(actor_id=actor.id, action="dataset.metadata_exported", details={"rows": count}))
    db.commit()
    return Response(output.getvalue(), media_type="text/csv", headers={
        "Content-Disposition": 'attachment; filename="raga-approved-dataset.csv"',
        "Cache-Control": "private, no-store",
    })
