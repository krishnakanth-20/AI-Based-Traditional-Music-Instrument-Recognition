"""Seed the educational catalog and optionally prepare licensed media."""

import argparse
from io import BytesIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

from sqlalchemy.orm import Session

from backend.config import Settings
from backend.database import create_database_engine
from backend.learning_api import MEDIA_DIR, image_path, sample_path
from backend.learning_content import LESSONS
from backend.learning_media import IMAGES, SAMPLES
from backend.models import Instrument, InstrumentSample, InstrumentTranslation, QuizQuestion


DISTRACTORS = {
    "sitar": ["sarod", "veena", "santoor"], "tabla": ["mridangam", "santoor", "harmonium"],
    "veena": ["sitar", "violin", "sarod"], "sarod": ["sitar", "veena", "violin"],
    "bansuri": ["shehnai", "nadaswaram", "harmonium"], "mridangam": ["tabla", "santoor", "tanpura"],
    "harmonium": ["veena", "tanpura", "shehnai"], "tanpura": ["sitar", "sarod", "santoor"],
    "nadaswaram": ["bansuri", "shehnai", "harmonium"], "shehnai": ["nadaswaram", "bansuri", "tabla"],
    "santoor": ["sitar", "sarod", "veena"], "violin": ["sitar", "veena", "sarod"],
}


def seed(db):
    for slug, (family, sources, _) in LESSONS.items():
        db.merge(Instrument(slug=slug, family=family, image=IMAGES[slug][1], sources=[
            dict(label=label, url=url) for label, url in sources
        ]))
    db.flush()
    for slug, (_, _, translations) in LESSONS.items():
        for language, (name, region, description, technique, traditions) in translations.items():
            db.merge(InstrumentTranslation(instrument_id=slug, language=language, name=name, content=dict(
                region=region, description=description, technique=technique,
                traditions=traditions, clue=f"{region}. {technique}",
            )))
    for slug, (_, credit, _, _) in SAMPLES.items():
        db.merge(InstrumentSample(id=slug, instrument_id=slug, credit=credit))
    db.flush()
    for slug, distractors in DISTRACTORS.items():
        db.merge(QuizQuestion(
            id=slug, instrument_id=slug, distractors=distractors,
            sample_id=slug if slug in SAMPLES and SAMPLES[slug][3] else None,
        ))
    db.commit()


def download(url, *, prefix=None):
    headers = {"User-Agent": "RagaStudio/1.0 (educational instrument library; Python urllib)"}
    if prefix:
        headers["Range"] = f"bytes=0-{prefix - 1}"
    request = Request(url, headers=headers)
    with urlopen(request, timeout=20) as response:
        data = response.read(prefix or 16 * 1024 * 1024 + 1)
    if len(data) > 16 * 1024 * 1024:
        raise ValueError("Media exceeds the download limit")
    return data


def fetch_media():
    from PIL import Image, ImageOps
    from audio.preprocessing import ffmpeg_executable

    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    failures = []
    for slug, (url, _) in IMAGES.items():
        if image_path(slug).is_file():
            continue
        try:
            with Image.open(BytesIO(download(url))) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
                image.thumbnail((900, 900), Image.Resampling.LANCZOS)
                with BytesIO() as outcome:
                    image.save(outcome, format="JPEG", quality=88)
                    image_path(slug).write_bytes(outcome.getvalue())
        except (OSError, ValueError) as exc:
            failures.append(f"{slug} image: {exc}")
    executable = ffmpeg_executable()
    with TemporaryDirectory(dir=MEDIA_DIR) as directory:
        for slug, (url, _, reuse, _) in SAMPLES.items():
            if sample_path(slug).is_file():
                continue
            source = MEDIA_DIR.parent / "demo" / reuse if reuse else None
            converted = Path(directory) / f"{slug}.wav"
            try:
                if source is None or not source.is_file():
                    source = Path(directory) / "download"
                    source.write_bytes(download(url, prefix=512 * 1024))
                subprocess.run([
                    executable, "-nostdin", "-v", "error", "-i", str(source), "-map", "0:a:0",
                    "-map_metadata", "-1", "-t", "12", "-ac", "1", "-ar", "22050",
                    "-c:a", "pcm_s16le", str(converted),
                ], check=True, timeout=30)
                converted.replace(sample_path(slug))
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                failures.append(f"{slug} audio: {exc}")
    print(f"Prepared {sum(image_path(slug).is_file() for slug in IMAGES)} images and "
          f"{sum(sample_path(slug).is_file() for slug in SAMPLES)} audio examples.")
    if failures:
        raise SystemExit("\n".join(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-media", action="store_true")
    args = parser.parse_args()
    engine = create_database_engine(Settings())
    if engine is None:
        raise SystemExit("Configure the existing PostgreSQL settings before seeding.")
    try:
        with Session(engine) as db:
            seed(db)
        print(f"Seeded {len(LESSONS)} instruments in English, Tamil and Hindi.")
    finally:
        engine.dispose()
    if args.fetch_media:
        fetch_media()


if __name__ == "__main__":
    main()
