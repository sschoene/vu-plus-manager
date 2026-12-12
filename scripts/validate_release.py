"""Check the self-contained source package and canonical release version."""

import argparse
import json
from pathlib import Path
import re

VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:(a|b|rc)(0|[1-9][0-9]*))?")
IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*)["']([^"']+)["']""")


def validate_release(root: Path, expected_version: str | None = None) -> tuple[str, bool]:
    """Validate metadata and bundled static imports without contacting a receiver."""
    integration = root / "custom_components/vuplus_manager"
    manifest = json.loads((integration / "manifest.json").read_text(encoding="utf-8"))
    version = manifest.get("version")
    if not isinstance(version, str) or not (match := VERSION.fullmatch(version)):
        raise ValueError("Manifest version must be X.Y.Z, optionally followed by aN, bN or rcN")
    if expected_version is not None:
        if not VERSION.fullmatch(expected_version):
            raise ValueError("Release version must be X.Y.Z, optionally followed by aN, bN or rcN")
        if expected_version != version:
            raise ValueError("Release version must exactly match manifest.json")
    if manifest.get("domain") != "vuplus_manager":
        raise ValueError("Manifest domain must match the integration directory")

    hacs = json.loads((root / "hacs.json").read_text(encoding="utf-8"))
    if hacs.get("zip_release") or hacs.get("filename"):
        raise ValueError("ZIP delivery requires a separate asset workflow; use source-based HACS delivery")
    if hacs.get("content_in_root"):
        raise ValueError("HACS content_in_root must be false for this package layout")
    for relative in (
        "__init__.py", "config_flow.py", "strings.json", "translations/en.json",
        "translations/de.json", "frontend/vuplus-manager-card.js", "frontend/movie-info.js",
        "frontend/tmdb-logo.svg", "tmdb.py", "brand/icon.png",
    ):
        if not (integration / relative).is_file():
            raise ValueError(f"Missing package file: {relative}")
    for path in integration.rglob("*.json"):
        json.loads(path.read_text(encoding="utf-8"))

    frontend = (integration / "frontend").resolve()
    for module in frontend.rglob("*.js"):
        for imported in IMPORT.findall(module.read_text(encoding="utf-8")):
            target = (module.parent / imported).resolve()
            if (
                not imported.startswith("./")
                or not target.is_relative_to(frontend)
                or not target.is_file()
            ):
                raise ValueError(f"Unbundled frontend module {imported!r} in {module.name}")
    return version, match.group(4) is not None


def main() -> None:
    """Emit GitHub-compatible release metadata or a visible validation error."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="", help="Exact intended release version, without v")
    args = parser.parse_args()
    try:
        version, prerelease = validate_release(Path(__file__).resolve().parents[1], args.version or None)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"version={version}")
    print(f"prerelease={str(prerelease).lower()}")


if __name__ == "__main__":
    main()
