"""Tests of ``sandbox/node_install.py``: version resolution, checksum verification and safe extraction."""

import hashlib
import io
import os
import tarfile
from pathlib import Path
from typing import Dict, List, Optional

import pytest

import node_install

INDEX = [
    {"version": "v27.1.2", "lts": False},
    {"version": "v27.0.0", "lts": False},
    {"version": "v26.3.1", "lts": "Krypton"},
    {"version": "v26.0.0", "lts": False},
]
ARCH = "x64"
VERSION = "26.3.1"
TARBALL = f"node-v{VERSION}-linux-{ARCH}.tar.xz"
BASE_URL = "https://nodejs.org/dist/"
INDEX_URL = f"{BASE_URL}index.json"
SUMS_URL = f"{BASE_URL}v{VERSION}/SHASUMS256.txt"
TARBALL_URL = f"{BASE_URL}v{VERSION}/{TARBALL}"
ROOT_DIR = f"node-v{VERSION}-linux-{ARCH}"
LINKED = ("node", "npm", "npx", "corepack")


@pytest.mark.parametrize(
    "spec, expected",
    [
        ("^26.1.0", "26.3.1"),
        ("~26.3", "26.3.1"),
        ("26", "26.3.1"),
        ("26.x", "26.3.1"),
        ("26.0", "26.0.0"),
        ("26.0.x", "26.0.0"),
        ("27.1.2", "27.1.2"),
        ("27", "27.1.2"),
        (">=24", "26.3.1"),
        (">=27", "27.1.2"),
        (">=26.3.2", "27.1.2"),
        ("^27.0.1", "27.1.2"),
        ("~27.0", "27.0.0"),
    ],
)
def test_resolve_version_picks_the_highest_version_that_satisfies_the_spec(spec, expected):
    assert node_install.resolve_version(spec, INDEX) == expected


@pytest.mark.parametrize("spec", ["28", "^26.4.0", "~26.1", "25.9.9", ">=28"])
def test_resolve_version_fails_when_no_version_satisfies_the_spec(spec):
    with pytest.raises(node_install.NodeInstallError) as error:
        node_install.resolve_version(spec, INDEX)

    assert spec in str(error.value)


def test_resolve_version_ignores_entries_without_a_valid_version():
    index = [{"version": "nightly"}, {"nope": 1}, "x", *INDEX]

    assert node_install.resolve_version("26", index) == VERSION


@pytest.mark.parametrize("machine, expected", [("x86_64", "x64"), ("aarch64", "arm64")])
def test_architecture_maps_the_machine_names(machine, expected):
    assert node_install.node_architecture(machine) == expected


def test_an_unsupported_architecture_fails_with_a_clear_message():
    with pytest.raises(node_install.NodeInstallError) as error:
        node_install.node_architecture("riscv64")

    assert "riscv64" in str(error.value)


def make_tarball(extra: Optional[List[tarfile.TarInfo]] = None, links: bool = True) -> bytes:
    """Build a small Node-like ``.tar.xz`` with the usual top folder."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:xz") as archive:
        names = LINKED if links else ("node",)
        for name in names:
            data = f"#!/bin/sh\necho {name}\n".encode()
            info = tarfile.TarInfo(f"{ROOT_DIR}/bin/{name}")
            info.size = len(data)
            info.mode = 0o755
            archive.addfile(info, io.BytesIO(data))
        for info in extra or []:
            archive.addfile(info, io.BytesIO(b"x"))
    return buffer.getvalue()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FakeNet:
    """Answers each URL from a table and records which ones were asked."""

    def __init__(self, tarball: bytes, sums: Optional[str] = None, index: Optional[bytes] = None) -> None:
        import json

        self.requested: List[str] = []
        sums_text = f"{sha(tarball)}  {TARBALL}\n" if sums is None else sums
        self.table: Dict[str, bytes] = {
            INDEX_URL: json.dumps(INDEX).encode() if index is None else index,
            SUMS_URL: sums_text.encode(),
            TARBALL_URL: tarball,
        }

    def __call__(self, url: str) -> bytes:
        self.requested.append(url)
        if url not in self.table:
            raise node_install.NodeInstallError(f"unexpected url {url}")
        return self.table[url]


@pytest.fixture
def paths(tmp_path):
    prefix = tmp_path / "opt" / "node-project"
    bin_dir = tmp_path / "usr" / "local" / "bin"
    bin_dir.mkdir(parents=True)
    return prefix, bin_dir, tmp_path / "work"


def run_install(spec, net, paths, machine="x86_64"):
    prefix, bin_dir, work = paths
    return node_install.main(
        [spec], fetch=net, machine=machine, prefix=prefix, bin_dir=bin_dir, work_dir=work
    )


def test_a_matching_checksum_extracts_into_the_prefix_and_links_the_binaries(paths):
    net = FakeNet(make_tarball())

    code = run_install("26", net, paths)

    prefix, bin_dir, _ = paths
    assert code == 0
    assert (prefix / "bin" / "node").is_file()
    for name in LINKED:
        link = bin_dir / name
        assert link.is_symlink()
        assert os.readlink(link) == str(prefix / "bin" / name)
    assert net.requested == [INDEX_URL, SUMS_URL, TARBALL_URL]


def test_the_extracted_files_are_readable_and_executable_by_others(paths):
    run_install("26", FakeNet(make_tarball()), paths)

    prefix, _, _ = paths
    mode = (prefix / "bin" / "node").stat().st_mode
    assert mode & 0o005 == 0o005


def test_the_download_folder_is_removed_after_a_successful_install(paths):
    run_install("26", FakeNet(make_tarball()), paths)

    assert not paths[2].exists() or list(paths[2].iterdir()) == []


def test_a_different_checksum_fails_prints_the_mismatch_and_changes_nothing(paths, capsys):
    prefix, bin_dir, work = paths
    prefix.mkdir(parents=True)
    (prefix / "keep.txt").write_text("old", encoding="utf-8")
    bad = "0" * 64
    net = FakeNet(make_tarball(), sums=f"{bad}  {TARBALL}\n")

    code = run_install("26", net, paths)

    out = capsys.readouterr()
    assert code != 0
    assert f"checksum mismatch for {TARBALL}: expected {bad}, got {sha(make_tarball())}" in out.err + out.out
    assert (prefix / "keep.txt").read_text(encoding="utf-8") == "old"
    assert not (prefix / "bin").exists()
    assert list(bin_dir.iterdir()) == []
    assert not work.exists() or list(work.iterdir()) == []


def test_a_checksum_that_is_not_hexadecimal_never_matches(paths):
    net = FakeNet(make_tarball(), sums=f"{'z' * 64}  {TARBALL}\n")

    assert run_install("26", net, paths) != 0
    assert not (paths[0] / "bin").exists()


def test_a_missing_checksum_line_fails_without_extracting(paths, capsys):
    net = FakeNet(make_tarball(), sums=f"{sha(b'x')}  node-v{VERSION}-darwin-arm64.tar.xz\n")

    code = run_install("26", net, paths)

    assert code != 0
    assert TARBALL in capsys.readouterr().err
    assert not (paths[0] / "bin").exists()


def test_a_checksum_line_for_another_file_with_the_same_suffix_is_not_used(paths):
    tarball = make_tarball()
    net = FakeNet(tarball, sums=f"{sha(tarball)}  x{TARBALL}\n")

    assert run_install("26", net, paths) != 0


def test_an_unsatisfiable_spec_fails_before_downloading_the_tarball(paths, capsys):
    net = FakeNet(make_tarball())

    code = run_install("28", net, paths)

    assert code != 0
    assert "28" in capsys.readouterr().err
    assert net.requested == [INDEX_URL]


def test_an_unsupported_architecture_fails_before_any_download(paths, capsys):
    net = FakeNet(make_tarball())

    code = run_install("26", net, paths, machine="riscv64")

    assert code != 0
    assert "riscv64" in capsys.readouterr().err
    assert net.requested == []


def test_an_invalid_argument_is_rejected_before_any_download(paths, capsys):
    net = FakeNet(make_tarball())

    code = run_install("26; id", net, paths)

    assert code != 0
    assert net.requested == []
    assert capsys.readouterr().err


def test_a_wrong_number_of_arguments_is_a_usage_error(paths):
    prefix, bin_dir, work = paths

    code = node_install.main([], fetch=FakeNet(b""), machine="x86_64", prefix=prefix, bin_dir=bin_dir, work_dir=work)

    assert code == node_install.USAGE_ERROR_CODE


def test_an_index_that_is_not_json_fails_with_a_clear_message(paths, capsys):
    net = FakeNet(make_tarball(), index=b"<html>")

    code = run_install("26", net, paths)

    assert code != 0
    assert "index.json" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["../evil.txt", "/etc/evil.txt", f"{ROOT_DIR}/../../evil.txt"])
def test_a_tarball_with_dangerous_paths_is_rejected_and_writes_nothing(paths, name, capsys):
    info = tarfile.TarInfo(name)
    info.size = 1
    tarball = make_tarball([info])
    net = FakeNet(tarball)

    code = run_install("26", net, paths)

    prefix, bin_dir, work = paths
    assert code != 0
    assert capsys.readouterr().err
    assert not (prefix / "bin").exists()
    assert list(bin_dir.iterdir()) == []
    assert not (prefix.parent / "evil.txt").exists()
    assert not Path("/etc/evil.txt").exists()


def test_a_tarball_symlink_that_points_outside_is_rejected(paths):
    info = tarfile.TarInfo(f"{ROOT_DIR}/lib/escape")
    info.type = tarfile.SYMTYPE
    info.linkname = "../../../../etc"
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:xz") as archive:
        archive.addfile(info)
    tarball = buffer.getvalue()

    assert run_install("26", FakeNet(tarball), paths) != 0
    assert not (paths[0] / "lib").exists()


def test_an_existing_install_is_replaced_by_the_new_one(paths):
    prefix, _, _ = paths
    prefix.mkdir(parents=True)
    (prefix / "old.txt").write_text("old", encoding="utf-8")

    code = run_install("26", FakeNet(make_tarball()), paths)

    assert code == 0
    assert not (prefix / "old.txt").exists()
    assert (prefix / "bin" / "node").is_file()


def test_existing_links_are_replaced(paths):
    _, bin_dir, _ = paths
    (bin_dir / "node").write_text("old", encoding="utf-8")

    assert run_install("26", FakeNet(make_tarball()), paths) == 0
    assert (bin_dir / "node").is_symlink()


def test_a_tarball_without_corepack_still_installs_the_rest(paths):
    assert run_install("26", FakeNet(make_tarball(links=False)), paths) == 0
    assert (paths[1] / "node").is_symlink()
    assert not (paths[1] / "corepack").exists()


def test_only_the_official_download_address_is_accepted():
    with pytest.raises(node_install.NodeInstallError):
        node_install.download("https://evil.example/dist/index.json", lambda url, timeout: io.BytesIO(b""))
    with pytest.raises(node_install.NodeInstallError):
        node_install.download("http://nodejs.org/dist/index.json", lambda url, timeout: io.BytesIO(b""))


def test_download_reads_the_body_of_an_official_url():
    seen = []

    def opener(url, timeout):
        seen.append((url, timeout))
        return io.BytesIO(b"body")

    assert node_install.download(INDEX_URL, opener) == b"body"
    assert seen == [(INDEX_URL, node_install.DOWNLOAD_TIMEOUT_S)]


@pytest.mark.parametrize("spec", [">=26.0.0", "^26.0.0", "~26.0.0", "26.0.0"])
def test_a_version_exactly_at_the_floor_satisfies_the_spec(spec):
    assert node_install.spec_matcher(spec)((26, 0, 0))


def archive_with(info: tarfile.TarInfo) -> tarfile.TarFile:
    """Return an in-memory archive that holds only ``info``."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        archive.addfile(info)
    buffer.seek(0)
    return tarfile.open(fileobj=buffer, mode="r")


def link_info(kind: bytes, name: str, target: str) -> tarfile.TarInfo:
    """Build a link member of the given ``kind`` that points to ``target``."""
    info = tarfile.TarInfo(name)
    info.type = kind
    info.linkname = target
    return info


@pytest.mark.parametrize(
    "kind, name, target",
    [
        (tarfile.LNKTYPE, f"{ROOT_DIR}/lib/hard", "../outside"),
        (tarfile.LNKTYPE, f"{ROOT_DIR}/lib/hard", "/etc/passwd"),
        (tarfile.SYMTYPE, f"{ROOT_DIR}/lib/soft", "../../../outside"),
        (tarfile.SYMTYPE, f"{ROOT_DIR}/lib/soft", "/etc"),
    ],
)
def test_links_that_leave_the_extraction_folder_are_rejected(kind, name, target):
    with archive_with(link_info(kind, name, target)) as archive:
        with pytest.raises(node_install.NodeInstallError) as error:
            node_install.check_member_names(archive)

    assert name in str(error.value)


@pytest.mark.parametrize(
    "kind, name, target",
    [
        (tarfile.LNKTYPE, f"{ROOT_DIR}/bin/hard", f"{ROOT_DIR}/bin/node"),
        (tarfile.SYMTYPE, f"{ROOT_DIR}/bin/npm", "../lib/npm/bin/npm-cli.js"),
    ],
)
def test_links_that_stay_inside_the_extraction_folder_are_accepted(kind, name, target):
    with archive_with(link_info(kind, name, target)) as archive:
        node_install.check_member_names(archive)


@pytest.mark.parametrize("kind", [tarfile.FIFOTYPE, tarfile.CHRTYPE, tarfile.BLKTYPE])
def test_devices_and_fifos_are_rejected(kind):
    info = tarfile.TarInfo(f"{ROOT_DIR}/dev/thing")
    info.type = kind

    with archive_with(info) as archive:
        with pytest.raises(node_install.NodeInstallError) as error:
            node_install.check_member_names(archive)

    assert f"{ROOT_DIR}/dev/thing" in str(error.value)


def test_a_hard_link_that_escapes_is_rejected_without_the_data_filter(paths, monkeypatch):
    monkeypatch.delattr(tarfile, "data_filter", raising=False)
    info = link_info(tarfile.LNKTYPE, f"{ROOT_DIR}/lib/hard", "../outside")
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:xz") as archive:
        archive.addfile(info)

    assert run_install("26", FakeNet(buffer.getvalue()), paths) != 0
    assert not (paths[0] / "lib").exists()


def test_a_good_tarball_installs_without_the_data_filter(paths, monkeypatch):
    monkeypatch.delattr(tarfile, "data_filter", raising=False)

    assert run_install("26", FakeNet(make_tarball()), paths) == 0
    assert (paths[0] / "bin" / "node").is_file()


def test_a_body_of_exactly_the_size_limit_is_accepted(monkeypatch):
    monkeypatch.setattr(node_install, "MAX_DOWNLOAD_BYTES", 10)

    assert node_install.download(INDEX_URL, lambda url, timeout: io.BytesIO(b"a" * 10)) == b"a" * 10


def test_a_body_one_byte_over_the_size_limit_is_rejected(monkeypatch):
    monkeypatch.setattr(node_install, "MAX_DOWNLOAD_BYTES", 10)

    with pytest.raises(node_install.NodeInstallError) as error:
        node_install.download(INDEX_URL, lambda url, timeout: io.BytesIO(b"a" * 11))

    assert INDEX_URL in str(error.value)


def build_tarball(members: List[tarfile.TarInfo]) -> bytes:
    """Build a ``.tar.xz`` that holds only ``members`` (no file contents)."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:xz") as archive:
        for info in members:
            archive.addfile(info)
    return buffer.getvalue()


def folder_info(name: str) -> tarfile.TarInfo:
    """Build a folder member."""
    info = tarfile.TarInfo(name)
    info.type = tarfile.DIRTYPE
    info.mode = 0o755
    return info


def open_archive(members: List[tarfile.TarInfo]) -> tarfile.TarFile:
    """Return an in-memory archive that holds ``members``."""
    return tarfile.open(fileobj=io.BytesIO(build_tarball(members)), mode="r:xz")


def test_chained_symlinks_that_climb_out_are_rejected_without_the_data_filter(tmp_path, monkeypatch):
    monkeypatch.delattr(tarfile, "data_filter", raising=False)
    escaped = tarfile.TarInfo(f"{ROOT_DIR}/d/escaped.txt")
    members = [
        folder_info(ROOT_DIR),
        folder_info(f"{ROOT_DIR}/a"),
        link_info(tarfile.SYMTYPE, f"{ROOT_DIR}/a/b", ".."),
        link_info(tarfile.SYMTYPE, f"{ROOT_DIR}/c", "a/b/.."),
        link_info(tarfile.SYMTYPE, f"{ROOT_DIR}/d", "c/.."),
        escaped,
    ]
    destination = tmp_path / "dest"

    with pytest.raises(node_install.NodeInstallError):
        node_install.extract_tarball(build_tarball(members), destination)

    assert not (tmp_path / "escaped.txt").exists()


def test_a_member_under_a_symlinked_folder_is_rejected():
    members = [
        folder_info(f"{ROOT_DIR}/real"),
        link_info(tarfile.SYMTYPE, f"{ROOT_DIR}/lib", "real"),
        tarfile.TarInfo(f"{ROOT_DIR}/lib/file.txt"),
    ]

    with open_archive(members) as archive:
        with pytest.raises(node_install.NodeInstallError) as error:
            node_install.check_member_names(archive)

    assert f"{ROOT_DIR}/lib/file.txt" in str(error.value)


def test_a_member_under_a_symlink_listed_after_it_in_the_archive_is_rejected():
    members = [
        tarfile.TarInfo(f"{ROOT_DIR}/lib/file.txt"),
        link_info(tarfile.SYMTYPE, f"{ROOT_DIR}/lib", "real"),
    ]

    with open_archive(members) as archive:
        with pytest.raises(node_install.NodeInstallError):
            node_install.check_member_names(archive)


def test_a_hard_link_that_goes_through_a_symlink_is_rejected():
    members = [
        link_info(tarfile.SYMTYPE, f"{ROOT_DIR}/s", "bin"),
        link_info(tarfile.LNKTYPE, f"{ROOT_DIR}/h", f"{ROOT_DIR}/s/node"),
    ]

    with open_archive(members) as archive:
        with pytest.raises(node_install.NodeInstallError) as error:
            node_install.check_member_names(archive)

    assert f"{ROOT_DIR}/h" in str(error.value)


def test_a_link_to_another_symlink_is_rejected():
    members = [
        link_info(tarfile.SYMTYPE, f"{ROOT_DIR}/a", "bin"),
        link_info(tarfile.SYMTYPE, f"{ROOT_DIR}/b", "a"),
    ]

    with open_archive(members) as archive:
        with pytest.raises(node_install.NodeInstallError) as error:
            node_install.check_member_names(archive)

    assert f"{ROOT_DIR}/b" in str(error.value)


def test_the_layout_of_the_official_tarball_is_accepted():
    members = [
        folder_info(ROOT_DIR),
        folder_info(f"{ROOT_DIR}/bin"),
        tarfile.TarInfo(f"{ROOT_DIR}/bin/node"),
        link_info(tarfile.SYMTYPE, f"{ROOT_DIR}/bin/npm", "../lib/node_modules/npm/bin/npm-cli.js"),
        link_info(tarfile.SYMTYPE, f"{ROOT_DIR}/bin/npx", "../lib/node_modules/npm/bin/npx-cli.js"),
        link_info(tarfile.SYMTYPE, f"{ROOT_DIR}/bin/corepack", "../lib/node_modules/corepack/dist/corepack.js"),
        folder_info(f"{ROOT_DIR}/lib/node_modules/npm/bin"),
        tarfile.TarInfo(f"{ROOT_DIR}/lib/node_modules/npm/bin/npm-cli.js"),
    ]

    with open_archive(members) as archive:
        node_install.check_member_names(archive)


def test_a_failed_request_is_reported_with_the_address_and_the_cause():
    def opener(url, timeout):
        raise OSError("connection reset")

    with pytest.raises(node_install.NodeInstallError) as error:
        node_install.download(INDEX_URL, opener)

    assert str(error.value) == node_install.DOWNLOAD_FAILED_MESSAGE.format(
        url=INDEX_URL, error="connection reset"
    )


def test_the_download_asks_for_one_byte_more_than_the_limit(monkeypatch):
    monkeypatch.setattr(node_install, "MAX_DOWNLOAD_BYTES", 10)
    asked: List[int] = []

    class Body(io.BytesIO):
        def read(self, size=-1):
            asked.append(size)
            return super().read(size)

    with pytest.raises(node_install.NodeInstallError):
        node_install.download(INDEX_URL, lambda url, timeout: Body(b"a" * 50))

    assert asked == [11]
