import os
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

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as c:
        yield c
