"""Installs the Node version a project declares in the sandbox container (runs as root, firewall active).

``python3 node_install.py <spec>`` resolves the version with ``https://nodejs.org/dist/index.json``,
downloads the official ``linux-<arch>`` tarball and ``SHASUMS256.txt``, verifies the sha256 of the
tarball and only then extracts it into ``/opt/node-project`` and links ``node``, ``npm``, ``npx`` and
``corepack`` in ``/usr/local/bin``. A checksum that does not match, a missing checksum line or a
tarball with unsafe paths ends with a non-zero code and leaves the prefix and the links as they were.
The network, the paths and the machine are parameters so tests never touch the real ones.
"""

import hashlib
import io
import json
import os
import platform
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, Callable, List, Optional, Sequence, Set, Tuple

import node_version

DIST_URL = "https://nodejs.org/dist/"
INDEX_NAME = "index.json"
SUMS_NAME = "SHASUMS256.txt"
DOWNLOAD_TIMEOUT_S = 120.0
MAX_DOWNLOAD_BYTES = 200_000_000
DEFAULT_PREFIX = Path("/opt/node-project")
DEFAULT_BIN_DIR = Path("/usr/local/bin")
LINKED_BINARIES = ("node", "npm", "npx", "corepack")
ARCHITECTURES = {"x86_64": "x64", "aarch64": "arm64"}
USAGE_ERROR_CODE = 2
FAILURE_CODE = 1
SUCCESS_CODE = 0
ARGUMENT_COUNT = 1
READABLE_MODE = 0o755
PARENT_PART = ".."
EXTRACT_FILTER_KEY = "filter"
EXTRACT_FILTER_VALUE = "data"
DATA_FILTER_ATTRIBUTE = "data_filter"
VERSION_PATTERN = re.compile(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)")
SUMS_LINE_PATTERN = re.compile(r"([0-9a-f]{64}) [ *](\S+)")
OPERATOR_CARET = "^"
OPERATOR_TILDE = "~"
OPERATOR_MIN = ">="
WILDCARD = "x"

Version = Tuple[int, int, int]
Fetcher = Callable[[str], bytes]
Opener = Callable[[str, float], Any]

USAGE_MESSAGE = "usage: node_install.py <version>"
ERROR_MESSAGE = "error: {detail}"
UNSUPPORTED_URL_MESSAGE = "refusing to download {url}: only {base} is allowed"
TOO_BIG_MESSAGE = "download of {url} is bigger than {limit} bytes"
UNSUPPORTED_ARCH_MESSAGE = "unsupported architecture '{machine}': only x86_64 and aarch64 are supported"
NO_MATCH_MESSAGE = "no Node version in nodejs.org/dist/index.json satisfies '{spec}'"
INVALID_INDEX_MESSAGE = "{name} is not valid JSON"
MISSING_SUM_MESSAGE = "{name} has no checksum line for {tarball}"
MISMATCH_MESSAGE = "checksum mismatch for {tarball}: expected {expected}, got {actual}"
DOWNLOAD_FAILED_MESSAGE = "{url}: {error}"
UNSAFE_MEMBER_MESSAGE = "the tarball has an unsafe path: {name}"
NO_ROOT_MESSAGE = "the tarball has no files"


class NodeInstallError(Exception):
    """The installation cannot continue; the message says why."""


def parse_version(text: str) -> Optional[Version]:
    """Parse a version of the index.

    Args:
        text: Version such as ``v26.3.1``.

    Returns:
        ``(major, minor, patch)``, or ``None`` if the text is not a version.
    """
    match = VERSION_PATTERN.fullmatch(text)
    return None if match is None else (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def spec_matcher(spec: str) -> Callable[[Version], bool]:
    """Build the predicate of a specification already validated by ``node_version``.

    Args:
        spec: ``X``, ``X.Y``, ``X.Y.Z``, wildcards, ``^``, ``~`` or ``>=`` forms.

    Returns:
        A function that tells whether a version satisfies the specification.
    """
    operator = next((op for op in (OPERATOR_CARET, OPERATOR_TILDE, OPERATOR_MIN) if spec.startswith(op)), "")
    parts = [part for part in spec[len(operator) :].split(".") if part != WILDCARD]
    numbers = [int(part) for part in parts]
    floor = tuple(numbers + [0] * (3 - len(numbers)))
    if operator == OPERATOR_MIN:
        return lambda version: version >= floor
    if operator == OPERATOR_TILDE:
        depth = 2 if len(numbers) > 1 else 1
        return lambda version: version >= floor and version[:depth] == tuple(numbers[:depth])
    if operator == OPERATOR_CARET:
        return lambda version: version >= floor and version[0] == numbers[0]
    return lambda version: version[: len(numbers)] == tuple(numbers)


def resolve_version(spec: str, index: Sequence[Any]) -> str:
    """Pick the exact version to install.

    The highest version that satisfies ``spec``; for ``>=X`` the default line wins if it satisfies it.

    Args:
        spec: Validated specification.
        index: Entries of ``nodejs.org/dist/index.json``; entries without a valid version are ignored.

    Returns:
        The version without the ``v`` prefix.

    Raises:
        NodeInstallError: If no version satisfies the specification.
    """
    versions: List[Version] = []
    for entry in index:
        parsed = parse_version(entry.get("version", "")) if isinstance(entry, dict) else None
        if parsed is not None and isinstance(entry.get("version"), str):
            versions.append(parsed)
    matches = [version for version in versions if spec_matcher(spec)(version)]
    if spec.startswith(OPERATOR_MIN):
        default_line = int(node_version.DEFAULT_NODE_SPEC)
        preferred = [version for version in matches if version[0] == default_line]
        matches = preferred or matches
    if not matches:
        raise NodeInstallError(NO_MATCH_MESSAGE.format(spec=spec))
    return ".".join(str(number) for number in max(matches))


def node_architecture(machine: str) -> str:
    """Map ``platform.machine()`` to the name Node uses in its file names.

    Args:
        machine: Value of ``platform.machine()``.

    Returns:
        ``x64`` or ``arm64``.

    Raises:
        NodeInstallError: If the architecture is not supported.
    """
    if machine not in ARCHITECTURES:
        raise NodeInstallError(UNSUPPORTED_ARCH_MESSAGE.format(machine=machine))
    return ARCHITECTURES[machine]


def download(url: str, opener: Opener = lambda url, timeout: urllib.request.urlopen(url, timeout=timeout)) -> bytes:
    """Download one official file; any other address is refused.

    Args:
        url: Must start with ``https://nodejs.org/dist/``.
        opener: Opens the URL (replaced by tests).

    Returns:
        The body.

    Raises:
        NodeInstallError: If the address is not official, the body is too big or the request fails.
    """
    if not url.startswith(DIST_URL):
        raise NodeInstallError(UNSUPPORTED_URL_MESSAGE.format(url=url, base=DIST_URL))
    try:
        with opener(url, DOWNLOAD_TIMEOUT_S) as response:
            body = response.read(MAX_DOWNLOAD_BYTES + 1)
    except OSError as error:
        raise NodeInstallError(DOWNLOAD_FAILED_MESSAGE.format(url=url, error=error)) from error
    if len(body) > MAX_DOWNLOAD_BYTES:
        raise NodeInstallError(TOO_BIG_MESSAGE.format(url=url, limit=MAX_DOWNLOAD_BYTES))
    return body


def expected_checksum(sums_text: str, tarball: str) -> str:
    """Return the sha256 that ``SHASUMS256.txt`` lists for ``tarball``.

    Args:
        sums_text: Content of ``SHASUMS256.txt``.
        tarball: Exact file name to look for.

    Returns:
        The 64-digit hexadecimal checksum.

    Raises:
        NodeInstallError: If the file has no line for exactly that name.
    """
    for line in sums_text.splitlines():
        match = SUMS_LINE_PATTERN.fullmatch(line.strip())
        if match and match.group(2) == tarball:
            return match.group(1)
    raise NodeInstallError(MISSING_SUM_MESSAGE.format(name=SUMS_NAME, tarball=tarball))


def walks_through_symlink(path: str, symlinks: Set[str]) -> bool:
    """Tell whether resolving ``path`` leaves the destination or stops at a symlink of the archive.

    Each component is resolved on its own, so ``a/b/..`` is unsafe when ``a/b`` is a symlink.

    Args:
        path: Relative path whose parts are walked one by one.
        symlinks: Normalized names of every symbolic link of the archive.

    Returns:
        ``True`` if a ``..`` climbs above the destination or any visited prefix is a symlink.
    """
    stack: List[str] = []
    for part in Path(path).parts:
        if part == PARENT_PART:
            if not stack:
                return True
            stack.pop()
            continue
        stack.append(part)
        if "/".join(stack) in symlinks:
            return True
    return False


def is_unsafe_member(member: tarfile.TarInfo, symlinks: Set[str]) -> bool:
    """Tell whether extracting ``member`` could write outside the destination.

    Args:
        member: Member to inspect.
        symlinks: Normalized names of every symbolic link of the archive.

    Returns:
        ``True`` for devices, absolute paths, ``..`` parts, members under a symlink, and links whose
        target is absolute, leaves the destination or goes through (or is) a symlink.
    """
    if member.isdev() or Path(member.name).is_absolute() or PARENT_PART in Path(member.name).parts:
        return True
    parent = os.path.dirname(os.path.normpath(member.name))
    if walks_through_symlink(parent, symlinks):
        return True
    if member.issym():
        target = os.path.join(os.path.dirname(member.name), member.linkname)
    elif member.islnk():
        target = member.linkname
    else:
        return False
    return Path(member.linkname).is_absolute() or walks_through_symlink(target, symlinks)


def check_member_names(archive: tarfile.TarFile) -> None:
    """Refuse unsafe members before extracting; it is the only protection without the ``data`` filter.

    Rejected: devices and FIFOs, absolute paths, ``..`` parts, members stored under a symbolic link,
    symbolic links whose target is absolute, leaves the destination or goes through (or is) another
    symbolic link, and hard links whose target (counted from the root of the archive) does the same.

    Args:
        archive: Open archive to inspect.

    Raises:
        NodeInstallError: On the first unsafe member.
    """
    members = archive.getmembers()
    symlinks = {os.path.normpath(member.name) for member in members if member.issym()}
    for member in members:
        if is_unsafe_member(member, symlinks):
            raise NodeInstallError(UNSAFE_MEMBER_MESSAGE.format(name=member.name))


def extract_tarball(data: bytes, destination: Path) -> Path:
    """Extract a Node tarball into ``destination``.

    The ``data`` extraction filter is used when ``tarfile`` has it (Python 3.12+ and security
    backports); otherwise ``check_member_names`` is the only protection.

    Args:
        data: Content of the ``.tar.xz`` file.
        destination: New folder to extract into.

    Returns:
        The folder that holds ``bin/``.

    Raises:
        NodeInstallError: If the tarball has unsafe paths or no files.
    """
    destination.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as archive:
        check_member_names(archive)
        options = (
            {EXTRACT_FILTER_KEY: EXTRACT_FILTER_VALUE} if hasattr(tarfile, DATA_FILTER_ATTRIBUTE) else {}
        )
        archive.extractall(destination, **options)
    roots = sorted(destination.iterdir())
    if not roots:
        raise NodeInstallError(NO_ROOT_MESSAGE)
    return roots[0]


def replace_prefix(source: Path, prefix: Path) -> None:
    """Move the extracted folder to ``prefix``, replacing what was there, readable by every user.

    Args:
        source: Extracted folder.
        prefix: Final installation folder.
    """
    if prefix.exists():
        shutil.rmtree(prefix)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(prefix))
    for folder, _, files in os.walk(prefix):
        os.chmod(folder, READABLE_MODE)
        for name in files:
            path = os.path.join(folder, name)
            if not os.path.islink(path):
                os.chmod(path, os.stat(path).st_mode | 0o444)


def link_binaries(prefix: Path, bin_dir: Path) -> None:
    """Link the binaries that exist in ``prefix/bin`` into ``bin_dir``, replacing old links.

    Args:
        prefix: Installation folder.
        bin_dir: Folder that receives the links.
    """
    for name in LINKED_BINARIES:
        target = prefix / "bin" / name
        if not target.exists():
            continue
        link = bin_dir / name
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to(target)


def install(
    spec: str, fetch: Fetcher, machine: str, prefix: Path, bin_dir: Path, work_dir: Path
) -> None:
    """Resolve, download, verify and install one Node version.

    Args:
        spec: Validated specification.
        fetch: Downloads a URL and returns its body.
        machine: Value of ``platform.machine()``.
        prefix: Final installation folder.
        bin_dir: Folder that receives the links.
        work_dir: Folder for temporary files.

    Raises:
        NodeInstallError: On any failure; ``prefix`` and the links are untouched until the
            checksum matched and the tarball was extracted.
    """
    arch = node_architecture(machine)
    try:
        index = json.loads(fetch(f"{DIST_URL}{INDEX_NAME}"))
    except ValueError as error:
        raise NodeInstallError(INVALID_INDEX_MESSAGE.format(name=INDEX_NAME)) from error
    version = resolve_version(spec, index if isinstance(index, list) else [])
    tarball = f"node-v{version}-linux-{arch}.tar.xz"
    base = f"{DIST_URL}v{version}/"
    expected = expected_checksum(fetch(f"{base}{SUMS_NAME}").decode("utf-8", "replace"), tarball)
    data = fetch(f"{base}{tarball}")
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise NodeInstallError(MISMATCH_MESSAGE.format(tarball=tarball, expected=expected, actual=actual))
    work_dir.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(dir=work_dir))
    try:
        extracted = extract_tarball(data, scratch / "extract")
        replace_prefix(extracted, prefix)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    link_binaries(prefix, bin_dir)


def main(
    argv: Sequence[str],
    fetch: Fetcher = download,
    machine: Optional[str] = None,
    prefix: Path = DEFAULT_PREFIX,
    bin_dir: Path = DEFAULT_BIN_DIR,
    work_dir: Optional[Path] = None,
) -> int:
    """Entry point: ``node_install.py <version>``.

    Args:
        argv: Arguments without the program name; exactly the version specification.
        fetch: Downloads a URL and returns its body.
        machine: Value of ``platform.machine()``; the real one if ``None``.
        prefix: Final installation folder.
        bin_dir: Folder that receives the links.
        work_dir: Folder for temporary files; a folder in the system temp folder if ``None``.

    Returns:
        ``0`` on success, ``2`` for a usage error and ``1`` for any other failure.
    """
    if len(argv) != ARGUMENT_COUNT:
        print(USAGE_MESSAGE, file=sys.stderr)
        return USAGE_ERROR_CODE
    try:
        spec = node_version.validate_spec(argv[0])
        install(
            spec,
            fetch,
            machine or platform.machine(),
            prefix,
            bin_dir,
            work_dir or Path(tempfile.gettempdir()) / "node-install",
        )
    except (NodeInstallError, node_version.NodeVersionError, OSError, tarfile.TarError) as error:
        print(ERROR_MESSAGE.format(detail=error), file=sys.stderr)
        return FAILURE_CODE
    return SUCCESS_CODE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
