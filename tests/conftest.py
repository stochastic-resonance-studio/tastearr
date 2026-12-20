import os

# Hermetic tests: a developer's on-disk .env (loaded by pydantic-settings in
# config.py) must NOT change test behavior. Environment variables take priority
# over the .env file, so forcing these to empty here keeps the suite in the
# open-auth / no-Lidarr-credentials state the API tests assume, regardless of
# what .env contains. Set before any app/config import instantiates Settings.
os.environ["APP_PASSWORD"] = ""
os.environ["LIDARR_URL"] = ""
os.environ["LIDARR_API_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from tastearr.main import app  # noqa: E402


@pytest.fixture
def client():
    return TestClient(app)
