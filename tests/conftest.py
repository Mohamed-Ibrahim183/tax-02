import os
import json
import sys
import tempfile
from pathlib import Path

# Isolated database + deterministic offline mode BEFORE the app is imported.
_tmp = tempfile.mkdtemp(prefix="tax02-test-")
os.environ["TAX_AI_DB"] = str(Path(_tmp) / "test.db")
os.environ.pop("TAX_AI_DATABASE_URL", None)
os.environ.pop("OPENAI_API_KEY", None)
os.environ["TAX_AI_DOTENV"] = "0"             # never read the developer's .env (Groq key) in tests
os.environ["LLM_PROVIDER"] = "none"           # deterministic answers; the Groq adapter is tested with mocked HTTP
for _var in ("GROQ_API_KEY", "ADMIN_TOKEN", "SUPERADMIN_TOKEN"):
    os.environ.pop(_var, None)                # dev mode by default; role tests set tokens with monkeypatch
os.environ.pop("ASR_ENABLED", None)
os.environ["TAX_AI_LOAD_OFFICIAL"] = "0"      # starter dataset only -> deterministic API tests
os.environ["EMBEDDING_PROVIDER"] = "hashing"  # offline dense vectors (no model download in CI)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import OFFICIAL_CORPUS, app, store  # noqa: E402
from app.official import document_to_package  # noqa: E402

# The reviewed answers exercised by the basic API and UI fixtures need their real
# passages. Larger catalogue and sample-only search tests use their own stores.
_REVIEW_FIXTURE_SOURCES = {
    "eta-law-no-6-of-2025", "eta-law-no-151-of-2026", "eta-law-no-152-of-2026",
    "eta-gazette-correction-149-150-151-of-2026",
}
for _source in json.loads(OFFICIAL_CORPUS.read_text(encoding="utf-8"))["documents"]:
    if _source["id"] in _REVIEW_FIXTURE_SOURCES:
        store.upsert_package(document_to_package(_source))


@pytest.fixture(scope="session")
def client():
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as c:
        yield c
