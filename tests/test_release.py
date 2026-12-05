"""Verify release versions and the source-based HACS package."""

import json
from pathlib import Path
import shutil

import pytest

from scripts.validate_release import validate_release

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def release_tree(tmp_path):
    """Copy only release inputs into an isolated fixture directory."""
    shutil.copytree(ROOT / "custom_components", tmp_path / "custom_components")
    shutil.copy(ROOT / "hacs.json", tmp_path / "hacs.json")
    return tmp_path


@pytest.mark.parametrize(
    ("version", "prerelease"),
    [("1.2.3", False), ("0.1.0b1", True), ("1.0.0a2", True), ("1.0.0rc1", True)],
)
def test_release_versions(release_tree, version, prerelease):
    """Accept canonical HA versions and distinguish prereleases."""
    manifest_path = release_tree / "custom_components/vuplus_manager/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["version"] = version
    manifest_path.write_text(json.dumps(manifest))
    assert validate_release(release_tree, version) == (version, prerelease)


@pytest.mark.parametrize("version", ["v0.1.0", "0.1", "01.1.0", "0.1.0-beta.1", "0.1.0\n"])
def test_invalid_release_version(release_tree, version):
    """Reject ambiguous, prefixed or noncanonical version inputs."""
    with pytest.raises(ValueError, match="version"):
        validate_release(release_tree, version)


def test_manifest_mismatch(release_tree):
    """Never prepare a tag that disagrees with the integration version."""
    with pytest.raises(ValueError, match="match"):
        validate_release(release_tree, "9.0.0")


@pytest.mark.parametrize(
    "module", ["translations/de.js", "translations/en.js", "card-editor.js", "epg-search-card.js"]
)
def test_missing_transitive_frontend_module(release_tree, module):
    """Fail if a local module imported by the shipped card is absent."""
    (release_tree / "custom_components/vuplus_manager/frontend" / module).unlink()
    with pytest.raises(ValueError, match="module"):
        validate_release(release_tree)


def test_external_frontend_dependency(release_tree):
    """Reject frontend imports that escape the self-contained integration."""
    module = release_tree / "custom_components/vuplus_manager/frontend/card-layout.js"
    module.write_text('import "./../../outside.js";\n')
    with pytest.raises(ValueError, match="module"):
        validate_release(release_tree)


def test_zip_delivery_is_not_silently_enabled(release_tree):
    """Require the delivery workflow to change before using ZIP-based HACS delivery."""
    (release_tree / "hacs.json").write_text('{"zip_release": true}')
    with pytest.raises(ValueError, match="ZIP"):
        validate_release(release_tree)


def test_invalid_packaged_json(release_tree):
    """Check all shipped JSON, not only the manifest."""
    (release_tree / "custom_components/vuplus_manager/strings.json").write_text("{")
    with pytest.raises(ValueError):
        validate_release(release_tree)
