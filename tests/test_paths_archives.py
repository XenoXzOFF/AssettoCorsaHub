"""Sécurité des chemins et extraction des archives."""

import io
import tarfile
import zipfile
from pathlib import Path

import pytest

from app.core.errors import ArchiveError, ConflictError, UnsafePathError
from app.core.paths import normalize_relative, safe_join, validate_install_dir
from app.services.archives import ArchiveLimits, extract_archive


def make_zip(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return path


@pytest.mark.parametrize(
    "name",
    ["../x", "a/../../x", "/etc/passwd", "C:\\x", "..\\x", "", "a\x00b", "nul.txt", "a:b", "x."],
)
def test_unsafe_names_are_rejected(name):
    with pytest.raises(UnsafePathError):
        normalize_relative(name)


def test_safe_join_accepts_nested_file(tmp_path):
    assert safe_join(tmp_path, "cfg\\a.ini") == tmp_path.resolve() / "cfg" / "a.ini"


def test_install_dir_rejects_home_root_and_relative():
    for value in (Path.home(), Path(Path.home().anchor), "relatif/dossier"):
        with pytest.raises(UnsafePathError):
            validate_install_dir(value)


def test_zip_extraction(tmp_path):
    archive = make_zip(tmp_path / "a.zip", {"dir/a.txt": b"bonjour"})
    assert extract_archive(archive, tmp_path / "out") == ["dir/a.txt"]
    assert (tmp_path / "out/dir/a.txt").read_bytes() == b"bonjour"


def test_zip_traversal_writes_nothing(tmp_path):
    archive = make_zip(tmp_path / "a.zip", {"ok.txt": b"1", "../evil.txt": b"2"})
    with pytest.raises(UnsafePathError):
        extract_archive(archive, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()
    assert not (tmp_path / "out/ok.txt").exists()


def test_existing_file_is_not_silently_replaced(tmp_path):
    archive = make_zip(tmp_path / "a.zip", {"a.txt": b"nouveau"})
    (tmp_path / "out").mkdir()
    (tmp_path / "out/a.txt").write_bytes(b"ancien")
    with pytest.raises(ConflictError):
        extract_archive(archive, tmp_path / "out")
    assert (tmp_path / "out/a.txt").read_bytes() == b"ancien"


def test_limits_and_case_duplicates(tmp_path):
    big = make_zip(tmp_path / "big.zip", {"a": b"0" * 100})
    with pytest.raises(ArchiveError):
        extract_archive(big, tmp_path / "o1", limits=ArchiveLimits(max_bytes=10))
    twins = make_zip(tmp_path / "twins.zip", {"a.txt": b"1", "A.txt": b"2"})
    with pytest.raises(ArchiveError):
        extract_archive(twins, tmp_path / "o2")


def test_tar_symlink_is_rejected(tmp_path):
    archive = tmp_path / "a.tar.gz"
    with tarfile.open(archive, "w:gz") as handle:
        link = tarfile.TarInfo("lien")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        handle.addfile(link)
    with pytest.raises(ArchiveError):
        extract_archive(archive, tmp_path / "out")


def test_tar_extraction_and_corrupted_archive(tmp_path):
    archive = tmp_path / "a.tar.gz"
    with tarfile.open(archive, "w:gz") as handle:
        info = tarfile.TarInfo("./bin/run")
        info.size = 2
        handle.addfile(info, io.BytesIO(b"ok"))
    assert extract_archive(archive, tmp_path / "out") == ["bin/run"]
    broken = tmp_path / "broken.zip"
    broken.write_bytes(b"pas une archive")
    with pytest.raises(ArchiveError):
        extract_archive(broken, tmp_path / "out2")
