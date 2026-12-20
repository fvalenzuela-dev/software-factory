"""The Node version a project declares and its installation in the sandbox container.

The version is read as data from the project files (``git show`` of a blob, which runs no filter
and no hook), validated with a strict pattern and only then handed, as its own argument and never
through a shell, to ``node_install.py``, which runs as root inside the container. A project that
declares nothing gets ``DEFAULT_NODE_SPEC``.
"""

import json
import re
from typing import TYPE_CHECKING, Callable, List, Optional

import docker_command
import launch_steps

if TYPE_CHECKING:  # pragma: no cover - only for the annotations
    from experiments import Context

DEFAULT_NODE_SPEC = "26"
NVMRC_FILE = ".nvmrc"
NODE_VERSION_FILE = ".node-version"
PACKAGE_FILE = "package.json"
SOURCES = (NVMRC_FILE, NODE_VERSION_FILE, PACKAGE_FILE)
MAX_FILE_BYTES = 1_000_000
LTS_ALIAS = "lts/*"
PREFIX_CHARACTERS = "v="
NUMBER = r"[0-9]{1,3}"
VERSION_SPEC_PATTERN = re.compile(
    rf"(?:(?:\^|~|>=){NUMBER}(?:\.{NUMBER}(?:\.{NUMBER})?)?"
    rf"|{NUMBER}(?:\.{NUMBER}(?:\.{NUMBER}|\.x)?|\.x)?)"
)
INSTALL_SCRIPT = f"{docker_command.PLUGIN_MOUNT_POINT}/sandbox/node_install.py"
CONTAINER_PYTHON = "python3"
READ_TIMEOUT_S = 30.0
GIT_COMMAND = ["git", "-C", docker_command.WORKSPACE_REPO, "show"]
NODE_STEP = "node"

ACCEPTED_FORMS = "26, 26.3, 26.3.1, 26.x, 26.3.x, ^26.1.0, ~26.3, >=24 or lts/* (one value, no spaces)"
FILE_TOO_BIG_MESSAGE = "{source} is bigger than {limit} bytes; declare the Node version in .nvmrc"
INVALID_SPEC_MESSAGE = "invalid Node version in {source}: {value}; accepted forms: " + ACCEPTED_FORMS
INVALID_JSON_MESSAGE = "{source} is not valid JSON; declare the Node version in .nvmrc"
INVALID_ENGINES_MESSAGE = "engines.node in {source} must be a string; declare the Node version in .nvmrc"
NOT_OBJECT_MESSAGE = "{source} must contain a JSON object"
INVALID_VERSION_FAILURE = "error: {detail}; no agent was launched and the container was kept for inspection"
VALUE_PREVIEW_LIMIT = 40


class NodeVersionError(ValueError):
    """The project declares a Node version that is not accepted."""


def validate_spec(value: str, source: str = "version") -> str:
    """Validate and normalize one Node version specification.

    Args:
        value: Text declared by the project (or the argument of the installer).
        source: File the value comes from, named in the error message.

    Returns:
        The normalized specification (no ``v`` or ``=`` prefix; ``lts/*`` becomes the default).

    Raises:
        NodeVersionError: If the value is not one of the accepted forms.
    """
    text = value.strip()
    if text == LTS_ALIAS:
        return DEFAULT_NODE_SPEC
    if text and text[0] in PREFIX_CHARACTERS:
        text = text[1:]
    if not VERSION_SPEC_PATTERN.fullmatch(text):
        preview = repr(value[:VALUE_PREVIEW_LIMIT])
        raise NodeVersionError(INVALID_SPEC_MESSAGE.format(source=source, value=preview))
    return text


def parse_version_file(text: str, source: str) -> str:
    """Read the version of a ``.nvmrc`` or ``.node-version`` file (one line).

    Args:
        text: Content of the file.
        source: File name, used in the error message.

    Returns:
        The normalized specification.

    Raises:
        NodeVersionError: If the value is not one of the accepted forms.
    """
    return validate_spec(text.strip(), source)


def parse_package_engines(text: str) -> Optional[str]:
    """Read ``engines.node`` of a ``package.json``.

    Args:
        text: Content of the file.

    Returns:
        The normalized specification, or ``None`` if the file does not declare ``engines.node``.

    Raises:
        NodeVersionError: If the file is not a JSON object, or the declaration is invalid.
    """
    try:
        data = json.loads(text)
    except ValueError as error:
        raise NodeVersionError(INVALID_JSON_MESSAGE.format(source=PACKAGE_FILE)) from error
    if not isinstance(data, dict):
        raise NodeVersionError(NOT_OBJECT_MESSAGE.format(source=PACKAGE_FILE))
    engines = data.get("engines")
    if engines is None:
        return None
    if not isinstance(engines, dict):
        raise NodeVersionError(INVALID_ENGINES_MESSAGE.format(source=PACKAGE_FILE))
    declared = engines.get("node")
    if declared is None:
        return None
    if not isinstance(declared, str):
        raise NodeVersionError(INVALID_ENGINES_MESSAGE.format(source=PACKAGE_FILE))
    return validate_spec(declared, PACKAGE_FILE)


def detect_spec(read_file: Callable[[str], Optional[str]]) -> str:
    """Return the Node version the project declares, following ``SOURCES`` in order.

    A missing file passes to the next source; a present file that is invalid fails and never
    falls back to the next one.

    Args:
        read_file: Returns the text of a project file, or ``None`` if the file does not exist.

    Returns:
        The specification, or ``DEFAULT_NODE_SPEC`` if no source declares one.

    Raises:
        NodeVersionError: If a present source is invalid or too big.
    """
    for source in SOURCES:
        text = read_file(source)
        if text is None:
            continue
        if len(text.encode()) > MAX_FILE_BYTES:
            raise NodeVersionError(FILE_TOO_BIG_MESSAGE.format(source=source, limit=MAX_FILE_BYTES))
        declared = parse_package_engines(text) if source == PACKAGE_FILE else parse_version_file(text, source)
        if declared is not None:
            return declared
    return DEFAULT_NODE_SPEC


def prepare_node(ctx: "Context", ref: str, collector: Optional[launch_steps.StepCollector]) -> Optional[str]:
    """Install in the container the Node version the project declares, as root.

    Args:
        ctx: Shared context of a container whose firewall is active and whose repo is cloned.
        ref: Git ref of the clone whose version files are read (``HEAD`` or ``origin/<branch>``).
        collector: Receives the measured ``node`` step, if given.

    Returns:
        An error message, or ``None`` if Node is installed.
    """
    mark = collector.begin() if collector else None
    failure = install_declared_node(ctx, ref)
    if collector:
        collector.end(launch_steps.STEP_NODE, mark, failure is None)
    return failure


def install_declared_node(ctx: "Context", ref: str) -> Optional[str]:
    """Read, validate and install the declared version (see ``prepare_node``).

    Args:
        ctx: Run context that executes commands in the container.
        ref: Git reference whose files declare the version.

    Returns:
        ``None`` on success, or the failure message.
    """

    def read_file(name: str) -> Optional[str]:
        """Return the content of ``name`` at ``ref``, or ``None`` if the file does not exist.

        Args:
            name: Path of the file inside the repository.

        Returns:
            The file content, or ``None``.
        """
        done = ctx.run_in_container(
            [*GIT_COMMAND, f"{ref}:{name}"], READ_TIMEOUT_S, user=docker_command.FACTORY_USER
        )
        return None if done.returncode else done.stdout

    try:
        spec = detect_spec(read_file)
    except NodeVersionError as error:
        return INVALID_VERSION_FAILURE.format(detail=error)
    install: List[str] = [CONTAINER_PYTHON, INSTALL_SCRIPT, spec]
    done = ctx.run_in_container(install, launch_steps.PREPARATION_TIMEOUT_S, user=docker_command.ROOT_USER)
    if done.returncode:
        return launch_steps.PREPARATION_FAILED_MESSAGE.format(step=NODE_STEP, code=done.returncode)
    return None
