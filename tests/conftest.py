import shutil
from pathlib import Path

import pytest


@pytest.fixture
def owner_a_root(tmp_path):
    project = Path(__file__).resolve().parents[1]
    shutil.copytree(project / "data/raw", tmp_path / "data/raw")
    return tmp_path
