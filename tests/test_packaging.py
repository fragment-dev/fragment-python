"""Tests for what the built distribution contains.

`poetry install` puts the source tree on the path, so `fragment/py.typed` is
found whether or not the build is configured to ship it. Only the built wheel
shows what a customer gets, and without the marker a type checker skips the
installed package entirely -- every call into the SDK goes unchecked, and the
typed batch payloads become decoration.

Offline; needs poetry on PATH.
"""

import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import List

import pytest
from packaging.requirements import Requirement

REPO_ROOT = Path(__file__).parent.parent
MARKER = "fragment/py.typed"

pytestmark = pytest.mark.skipif(
    shutil.which("poetry") is None, reason="needs poetry to build the wheel"
)


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    output = tmp_path_factory.mktemp("dist")
    subprocess.run(
        ["poetry", "build", "--format", "wheel", "--output", str(output)],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
    )
    built = list(output.glob("*.whl"))
    assert len(built) == 1, built
    return built[0]


def test_the_marker_file_exists_in_the_source_tree() -> None:
    assert (REPO_ROOT / MARKER).is_file()


def test_the_wheel_ships_the_marker(wheel: Path) -> None:
    with zipfile.ZipFile(wheel) as archive:
        assert MARKER in archive.namelist(), archive.namelist()[:20]


def test_the_wheel_ships_both_sdks(wheel: Path) -> None:
    """A marker only helps for modules that are actually packaged."""
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    assert "fragment/sdk/typed_entries.py" in names
    assert "fragment/sync_sdk/typed_entries.py" in names


@pytest.fixture(scope="module")
def requirements(wheel: Path) -> List[str]:
    with zipfile.ZipFile(wheel) as archive:
        (metadata,) = [n for n in archive.namelist() if n.endswith("/METADATA")]
        return [
            line.removeprefix("Requires-Dist:").strip()
            for line in archive.read(metadata).decode().splitlines()
            if line.startswith("Requires-Dist:")
        ]


def test_the_default_install_is_only_httpx2_and_pydantic(
    requirements: List[str],
) -> None:
    """A dependency added here lands in every customer's tree and advisory
    feed. authlib and httpx were both dropped for that reason."""
    default = sorted(
        Requirement(line).name for line in requirements if "extra ==" not in line
    )
    assert default == ["httpx2", "pydantic"]


def test_the_codegen_extra_carries_the_generator(requirements: List[str]) -> None:
    codegen = sorted(
        Requirement(line).name for line in requirements if 'extra == "codegen"' in line
    )
    assert codegen == ["ariadne-codegen", "click", "graphql-core"]
