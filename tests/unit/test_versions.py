"""The version is written in several places; they must agree."""

import json
import re
from pathlib import Path

import voxcode
from voxcode.config.settings import settings

ROOT = Path(__file__).resolve().parents[2]


def test_version_is_the_same_everywhere():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    declared = re.search(r'^version = "([^"]+)"', pyproject, re.M).group(1)
    extension = json.loads((ROOT / "vscode-extension" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "vscode-extension" / "package-lock.json").read_text(encoding="utf-8"))
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    assert voxcode.__version__ == declared == extension["version"] == lock["version"]
    assert voxcode.__version__ == settings.APP_VERSION  # what /health reports
    assert f"## [{declared}]" in changelog
