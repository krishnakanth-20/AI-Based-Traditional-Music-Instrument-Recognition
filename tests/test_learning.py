from uuid import UUID

import pytest

from backend import learning_api
from backend.models import QuizAttempt
from backend.seed_learning import seed
from test_audio import wav_bytes
from test_auth import anyio_backend, bearer, client, database_sessions, registered_tokens, registration, settings

pytestmark = pytest.mark.anyio
BASE = "/api/learning"


@pytest.fixture
def catalog(database_sessions, tmp_path, monkeypatch):
    monkeypatch.setattr(learning_api, "MEDIA_DIR", tmp_path)
    # Transport-only fixture. Production examples come from the licensed media manifest.
    learning_api.sample_path("sitar").write_bytes(wav_bytes(silence=True))
    with database_sessions() as db:
        seed(db)
        seed(db)


async def test_catalog_translations_filters_and_sources(client, catalog):
    for language in ("en", "ta", "hi"):
        response = await client.get(f"{BASE}/instruments", params={"language": language})
        assert response.status_code == 200
        assert len(response.json()) == 12
        assert len({instrument["slug"] for instrument in response.json()}) == 12
        assert {instrument["family"] for instrument in response.json()} == {
            "strings", "wind", "percussion", "keyboard",
        }
    tamil = await client.get(f"{BASE}/instruments", params={"language": "ta", "q": "சித்தார்", "family": "strings"})
    assert [instrument["slug"] for instrument in tamil.json()] == ["sitar"]
    hindi = (await client.get(f"{BASE}/instruments/sitar", params={"language": "hi"})).json()
    assert hindi["name"] == "सितार"
    assert all(hindi[field] for field in ("description", "technique", "region", "traditions"))
    assert all(source["url"].startswith("https://") for source in hindi["sources"])
    sample = hindi["samples"][0]
    assert sample["artist"] == "Sanath311" and sample["license"] == "CC BY-SA 3.0"
    assert (await client.get(sample["url"])).headers["content-type"] == "audio/wav"
    assert (await client.get(f"{BASE}/instruments/nonexistent")).status_code == 404
    assert (await client.get(f"{BASE}/instruments", params={"language": "fr"})).status_code == 422


async def test_scoring_and_attempt_isolation(client, catalog, registration, database_sessions):
    owner = bearer((await registered_tokens(client, registration))["access_token"])
    other = bearer((await registered_tokens(
        client, {**registration, "email": "quiz-other@example.com"}
    ))["access_token"])
    response = await client.post(f"{BASE}/quizzes", headers=owner, json={"language": "ta"})
    assert response.status_code == 201
    attempt = response.json()
    path = f"{BASE}/quizzes/{attempt['id']}"
    assert len(attempt["questions"]) == attempt["total"] == 12
    assert attempt["score"] is None
    assert all(set(question) == {"id", "prompt", "options", "kind", "audio_url"} for question in attempt["questions"])
    audio = [question for question in attempt["questions"] if question["kind"] == "audio"]
    assert len(audio) == 1
    audio_path = audio[0]["audio_url"]
    assert "sitar" not in audio_path
    assert (await client.get(audio_path)).status_code == 401
    assert (await client.get(audio_path, headers=owner)).status_code == 200
    assert (await client.get(audio_path, headers=other)).status_code == 404
    assert (await client.get(path, headers=other)).status_code == 404
    assert (await client.get(path, headers=owner)).json() == attempt
    assert (await client.get(f"{BASE}/quizzes/history")).status_code == 401
    assert (await client.get(f"{BASE}/quizzes/history", headers=other)).json() == []

    with database_sessions() as db:
        row = db.get(QuizAttempt, UUID(attempt["id"]))
        answers = {item["id"]: item["correct"] for item in row.questions}
    first = next(iter(answers))
    assert (await client.post(path + "/submit", headers=other, json={"answers": answers})).status_code == 404
    assert (await client.post(path + "/submit", headers=owner, json={"answers": {first: 0}})).status_code == 422
    answers[first] = (answers[first] + 1) % 4
    submission = {"answers": answers}
    response = await client.post(path + "/submit", headers=owner, json=submission)
    assert response.status_code == 200
    result = response.json()
    assert result["score"] == 11
    assert all(question["explanation"] for question in result["questions"])
    audio_result = next(question for question in result["questions"] if question["kind"] == "audio")
    assert audio_result["audio_credit"]["artist"] == "Sanath311"
    assert (await client.post(path + "/submit", headers=owner, json=submission)).json() == result
    answers[first] = (answers[first] + 1) % 4
    assert (await client.post(path + "/submit", headers=owner, json=submission)).status_code == 409
    assert (await client.get(path, headers=owner)).json() == result
    assert (await client.get(f"{BASE}/quizzes/history", headers=owner)).json()[0]["score"] == 11
