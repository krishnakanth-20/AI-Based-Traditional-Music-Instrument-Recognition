"""Educational catalog and private, server-scored quizzes."""

from datetime import UTC, datetime
from pathlib import Path
from random import SystemRandom
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import or_, select

from backend.auth import DatabaseSession, current_user
from backend.models import Instrument, InstrumentSample, InstrumentTranslation, QuizAttempt, QuizQuestion, User

router = APIRouter(prefix="/api/learning", tags=["learning"])
Owner = Annotated[User, Depends(current_user)]
Language = Literal["en", "ta", "hi"]
Family = Literal["strings", "wind", "percussion", "keyboard"]
QuestionKey = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
MEDIA_DIR = Path(__file__).resolve().parents[1] / "data" / "learning-media"
PROMPTS = {
    "en": ("Which instrument do you hear?", "Which instrument matches this description?"),
    "ta": ("எந்த இசைக்கருவியின் ஒலியைக் கேட்கிறீர்கள்?", "இந்த விளக்கம் எந்த இசைக்கருவிக்குப் பொருந்துகிறது?"),
    "hi": ("आप कौन-सा वाद्य सुन रहे हैं?", "यह वर्णन किस वाद्य का है?"),
}
randomizer = SystemRandom()


class StartQuiz(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Language = "en"


class SubmitQuiz(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: dict[QuestionKey, Annotated[int, Field(ge=0, le=3, strict=True)]] = Field(min_length=1, max_length=12)


def image_path(slug):
    return MEDIA_DIR / f"{slug}.jpg"


def sample_path(sample_id):
    return MEDIA_DIR / f"{sample_id}.wav"


def instrument_summary(instrument, translation):
    image = instrument.image
    if image and image_path(instrument.slug).is_file():
        image = {**image, "url": f"/api/learning/images/{instrument.slug}"}
    else:
        image = None
    return {
        "slug": instrument.slug, "family": instrument.family, "name": translation.name,
        "region": translation.content["region"], "image": image,
    }


@router.get("/instruments")
def instruments(
    db: DatabaseSession, language: Language = "en", family: Family | None = None,
    q: Annotated[str, Query(max_length=100)] = "",
):
    query = select(Instrument, InstrumentTranslation).join(InstrumentTranslation).where(
        InstrumentTranslation.language == language
    )
    if family:
        query = query.where(Instrument.family == family)
    if q.strip():
        term = q.strip().lower()
        query = query.where(or_(Instrument.slug.contains(term, autoescape=True),
                                InstrumentTranslation.name.icontains(term, autoescape=True)))
    return [instrument_summary(instrument, translation) for instrument, translation in
            db.execute(query.order_by(Instrument.slug))]


@router.get("/instruments/{slug}")
def instrument_detail(slug: str, db: DatabaseSession, language: Language = "en"):
    result = db.execute(select(Instrument, InstrumentTranslation).join(InstrumentTranslation).where(
        Instrument.slug == slug, InstrumentTranslation.language == language
    )).one_or_none()
    if result is None:
        raise HTTPException(404, "Instrument not found")
    instrument, translation = result
    samples = db.scalars(select(InstrumentSample).where(InstrumentSample.instrument_id == slug).order_by(InstrumentSample.id))
    return {
        **instrument_summary(instrument, translation), **translation.content,
        "language": language, "sources": instrument.sources,
        "samples": [
            {**sample.credit, "id": sample.id, "url": f"/api/learning/samples/{sample.id}"}
            for sample in samples if sample_path(sample.id).is_file()
        ],
    }


@router.get("/images/{slug}", response_class=FileResponse)
def instrument_image(slug: str, db: DatabaseSession):
    instrument = db.get(Instrument, slug)
    if instrument is None or not instrument.image or not image_path(instrument.slug).is_file():
        raise HTTPException(404, "Image not available")
    return FileResponse(image_path(instrument.slug), media_type="image/jpeg")


@router.get("/samples/{sample_id}", response_class=FileResponse)
def instrument_audio(sample_id: str, db: DatabaseSession):
    sample = db.get(InstrumentSample, sample_id)
    if sample is None or not sample_path(sample.id).is_file():
        raise HTTPException(404, "Sample not available")
    return FileResponse(sample_path(sample.id), media_type="audio/wav")


def owned_attempt(db, owner, attempt_id, *, lock=False):
    query = select(QuizAttempt).where(QuizAttempt.id == attempt_id, QuizAttempt.owner_id == owner.id)
    attempt = db.scalar(query.with_for_update() if lock else query)
    if attempt is None:
        raise HTTPException(404, "Quiz attempt not found")
    return attempt


def attempt_summary(attempt):
    def utc(value):
        return value.replace(tzinfo=value.tzinfo or UTC).astimezone(UTC) if value else None

    return {
        "id": attempt.id, "language": attempt.language, "score": attempt.score,
        "total": len(attempt.questions), "created_at": utc(attempt.created_at),
        "submitted_at": utc(attempt.submitted_at),
    }


def attempt_detail(attempt):
    questions = []
    for question in attempt.questions:
        audio = question["sample_id"] is not None
        public = {field: question[field] for field in ("id", "prompt", "options")}
        public["kind"] = "audio" if audio else "text"
        public["audio_url"] = (
            f"/api/learning/quizzes/{attempt.id}/audio/{question['id']}" if audio else None
        )
        if attempt.submitted_at is not None:
            public.update(
                selected=attempt.answers[question["id"]], correct=question["correct"],
                explanation=question["explanation"], audio_credit=question["audio_credit"],
            )
        questions.append(public)
    return {**attempt_summary(attempt), "questions": questions}


@router.post("/quizzes", status_code=201)
def start_quiz(body: StartQuiz, owner: Owner, db: DatabaseSession):
    translations = {item.instrument_id: item for item in db.scalars(
        select(InstrumentTranslation).where(InstrumentTranslation.language == body.language)
    )}
    samples = {item.id: item for item in db.scalars(select(InstrumentSample)) if sample_path(item.id).is_file()}
    questions = []
    audio_prompt, text_prompt = PROMPTS[body.language]
    for question in db.scalars(select(QuizQuestion)):
        choices = [question.instrument_id, *question.distractors]
        randomizer.shuffle(choices)
        translation = translations[question.instrument_id]
        sample = samples.get(question.sample_id)
        questions.append({
            "id": uuid4().hex,
            "prompt": audio_prompt if sample else f"{text_prompt} {translation.content['clue']}",
            "options": [translations[option].name for option in choices],
            "correct": choices.index(question.instrument_id),
            "explanation": translation.content["description"] + " " + translation.content["technique"],
            "sample_id": sample.id if sample else None,
            "audio_credit": sample.credit if sample else None,
        })
    if not questions:
        raise HTTPException(503, "Quiz questions are not available")
    randomizer.shuffle(questions)
    attempt = QuizAttempt(owner_id=owner.id, language=body.language, questions=questions)
    db.add(attempt)
    db.flush()
    payload = attempt_detail(attempt)
    db.commit()
    return payload


@router.get("/quizzes/history")
def quiz_history(
    owner: Owner, db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
):
    return [attempt_summary(attempt) for attempt in db.scalars(
        select(QuizAttempt).where(QuizAttempt.owner_id == owner.id)
        .order_by(QuizAttempt.created_at.desc(), QuizAttempt.id.desc()).limit(limit).offset(offset)
    )]


@router.get("/quizzes/{attempt_id}")
def get_quiz(attempt_id: UUID, owner: Owner, db: DatabaseSession):
    return attempt_detail(owned_attempt(db, owner, attempt_id))


@router.get("/quizzes/{attempt_id}/audio/{question_id}", response_class=Response)
def quiz_audio(attempt_id: UUID, question_id: QuestionKey, owner: Owner, db: DatabaseSession):
    attempt = owned_attempt(db, owner, attempt_id)
    question = next((item for item in attempt.questions if item["id"] == question_id), None)
    if question is None or not question["sample_id"] or not sample_path(question["sample_id"]).is_file():
        raise HTTPException(404, "Question audio not available")
    return Response(sample_path(question["sample_id"]).read_bytes(), media_type="audio/wav", headers={
        "Cache-Control": "private, no-store",
    })


@router.post("/quizzes/{attempt_id}/submit")
def submit_quiz(attempt_id: UUID, body: SubmitQuiz, owner: Owner, db: DatabaseSession):
    attempt = owned_attempt(db, owner, attempt_id, lock=True)
    if attempt.submitted_at is not None:
        if attempt.answers != body.answers:
            raise HTTPException(409, "This quiz has already been submitted")
        return attempt_detail(attempt)
    expected = {question["id"] for question in attempt.questions}
    if body.answers.keys() != expected:
        raise HTTPException(422, "Answer every question in this quiz")
    attempt.answers = body.answers
    attempt.score = sum(body.answers[item["id"]] == item["correct"] for item in attempt.questions)
    attempt.submitted_at = datetime.now(UTC)
    payload = attempt_detail(attempt)
    db.commit()
    return payload
