import os
import sys
import tempfile
from pathlib import Path

# Isolated database + deterministic offline mode BEFORE the app is imported.
_tmp = tempfile.mkdtemp(prefix="tax02-test-")
os.environ["TAX_AI_DB"] = str(Path(_tmp) / "test.db")
os.environ.pop("OPENAI_API_KEY", None)
os.environ.pop("ASR_ENABLED", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
