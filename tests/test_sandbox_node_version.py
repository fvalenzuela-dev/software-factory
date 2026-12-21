"""Tests of ``sandbox/node_version.py``: detection of the Node version a project declares and its preparation."""

import json
from typing import Dict, List, Optional

import pytest

import docker_command
import experiments
import node_version
from sandbox_support import FakeRunner, is_node_install, is_node_read
from test_sandbox_experiments import copy_context

DEFAULT = "26"
MISSING_CODE = 128
INSTALL_FAILED_CODE = 7
MALICIOUS_VALUES = [
    "26; rm -rf /",
    "$(id)",
    "`id`",
    "26 27",
    "../26",
    "/usr/bin/node",
    "26\n27",
    "lts/iron",
    "node",
    "",
    "26 || 27",
    ">=18 <22",
    "'26'",
    '"26"',
    "26.1.2.3",
    "x",
]


def reader(files: Dict[str, str]):
    """Return a file reader that answers from ``files`` and ``None`` for any other name."""
    return lambda name: files.get(name)


def package(engines_node) -> str:
    return json.dumps({"name": "demo", "engines": {"node": engines_node}})


def test_detects_the_version_of_nvmrc_without_its_line_break():
    assert node_version.detect_spec(reader({".nvmrc": "27.1.0\n"})) == "27.1.0"


def test_detects_node_version_file_and_drops_the_v_prefix():
    assert node_version.detect_spec(reader({".node-version": "v26.2.0"})) == "26.2.0"


def test_detects_engines_node_of_package_json():
    assert node_version.detect_spec(reader({"package.json": package("^26.1.0")})) == "^26.1.0"


def test_nvmrc_wins_over_node_version_and_package_json():
    files = {".nvmrc": "27", ".node-version": "26", "package.json": package("25")}

    assert node_version.detect_spec(reader(files)) == "27"


def test_node_version_wins_over_package_json():
    files = {".node-version": "26", "package.json": package("27")}

    assert node_version.detect_spec(reader(files)) == "26"


def test_without_any_source_the_default_is_used_and_it_is_not_node_20():
    assert node_version.detect_spec(reader({})) == node_version.DEFAULT_NODE_SPEC == DEFAULT


def test_package_json_without_engines_uses_the_default():
    files = {"package.json": json.dumps({"name": "demo"})}

    assert node_version.detect_spec(reader(files)) == DEFAULT


def test_package_json_with_engines_but_without_node_uses_the_default():
    files = {"package.json": json.dumps({"engines": {"npm": ">=9"}})}

    assert node_version.detect_spec(reader(files)) == DEFAULT


def test_lts_star_means_the_default():
    assert node_version.detect_spec(reader({".nvmrc": "lts/*"})) == DEFAULT


@pytest.mark.parametrize(
    "value, expected",
    [
        ("26", "26"),
        ("26.3", "26.3"),
        ("26.3.1", "26.3.1"),
        ("v26.3.1", "26.3.1"),
        ("=26.3.1", "26.3.1"),
        ("26.x", "26.x"),
        ("26.3.x", "26.3.x"),
        ("^26", "^26"),
        ("^26.1", "^26.1"),
        ("^26.1.0", "^26.1.0"),
        ("~26.3", "~26.3"),
        ("~26.3.1", "~26.3.1"),
        (">=24", ">=24"),
        (">=24.1", ">=24.1"),
        (">=24.1.2", ">=24.1.2"),
        ("  26 ", "26"),
    ],
)
def test_accepted_forms_are_validated_and_normalized(value, expected):
    assert node_version.validate_spec(value, ".nvmrc") == expected


@pytest.mark.parametrize("value", MALICIOUS_VALUES)
def test_invalid_values_in_nvmrc_are_rejected_naming_the_source(value):
    with pytest.raises(node_version.NodeVersionError) as error:
        node_version.detect_spec(reader({".nvmrc": value}))

    assert ".nvmrc" in str(error.value)
    assert "26" in str(error.value)


def test_an_invalid_nvmrc_does_not_fall_back_to_node_version():
    files = {".nvmrc": "node", ".node-version": "26"}

    with pytest.raises(node_version.NodeVersionError) as error:
        node_version.detect_spec(reader(files))

    assert ".nvmrc" in str(error.value)


def test_an_invalid_engines_value_is_rejected_naming_package_json():
    with pytest.raises(node_version.NodeVersionError) as error:
        node_version.detect_spec(reader({"package.json": package(">=18 <22")}))

    assert "package.json" in str(error.value)


@pytest.mark.parametrize("text", ["{not json", "[]", "null"])
def test_package_json_that_is_not_an_object_is_rejected(text):
    with pytest.raises(node_version.NodeVersionError) as error:
        node_version.detect_spec(reader({"package.json": text}))

    assert "package.json" in str(error.value)


@pytest.mark.parametrize("value", [26, ["26"], {"a": 1}, True])
def test_engines_node_that_is_not_a_string_is_rejected(value):
    with pytest.raises(node_version.NodeVersionError) as error:
        node_version.detect_spec(reader({"package.json": package(value)}))

    assert "package.json" in str(error.value)


def test_engines_that_is_not_an_object_is_rejected():
    text = json.dumps({"engines": "node 26"})

    with pytest.raises(node_version.NodeVersionError) as error:
        node_version.detect_spec(reader({"package.json": text}))

    assert "package.json" in str(error.value)


def test_a_file_bigger_than_the_limit_is_rejected_without_parsing_it():
    text = "2" * (node_version.MAX_FILE_BYTES + 1)

    with pytest.raises(node_version.NodeVersionError) as error:
        node_version.detect_spec(reader({".nvmrc": text}))

    assert ".nvmrc" in str(error.value)


def test_a_file_exactly_at_the_limit_is_still_read():
    text = json.dumps({"engines": {"node": "26"}}).ljust(node_version.MAX_FILE_BYTES)

    assert node_version.detect_spec(reader({"package.json": text})) == "26"


def test_the_sources_and_their_order_are_fixed():
    assert node_version.SOURCES == (".nvmrc", ".node-version", "package.json")


# ---------------------------------------------------------------- prepare_node


def node_runner(files: Optional[Dict[str, str]] = None, install_code: int = 0) -> FakeRunner:
    """A fake border that answers ``git show`` from ``files`` and the installer with ``install_code``."""
    files = files or {}

    def handler(args: List[str], stdin):  # noqa: ARG001
        raise AssertionError("no claude call is expected")

    runner = FakeRunner(handler=handler)
    original = runner.answer_other

    def answer(arguments: List[str]):
        if is_node_read(arguments):
            name = arguments[-1].split(":", 1)[1]
            if name in files:
                return experiments.CommandOutput(0, files[name], "")
            return experiments.CommandOutput(MISSING_CODE, "", "fatal")
        if is_node_install(arguments):
            return experiments.CommandOutput(install_code, "", "boom")
        return original(arguments)

    runner.answer_other = answer
    return runner


def test_prepare_node_reads_with_git_show_as_factory_and_installs_as_root(tmp_path):
    runner = node_runner({".nvmrc": "27.1.0\n"})
    ctx = copy_context(tmp_path, runner)

    failure = node_version.prepare_node(ctx, "HEAD", None)

    reads = runner.matching(is_node_read)
    installs = runner.matching(is_node_install)
    assert failure is None
    assert reads[0].args[-1] == "HEAD:.nvmrc"
    assert reads[0].args[reads[0].args.index("git") :][:3] == ["git", "-C", docker_command.WORKSPACE_REPO]
    assert "show" in reads[0].args
    assert reads[0].args[reads[0].args.index("-u") + 1] == docker_command.FACTORY_USER
    assert len(installs) == 1
    assert installs[0].args[installs[0].args.index("-u") + 1] == "root"
    assert installs[0].args[-1] == "27.1.0"
    assert runner.calls.index(reads[0]) < runner.calls.index(installs[0])


def test_prepare_node_passes_the_version_as_its_own_argument_and_never_through_a_shell(tmp_path):
    runner = node_runner({".nvmrc": "^26.1.0"})
    ctx = copy_context(tmp_path, runner)

    node_version.prepare_node(ctx, "HEAD", None)

    install = runner.matching(is_node_install)[0].args
    assert install[-2].endswith("sandbox/node_install.py")
    assert install[-1] == "^26.1.0"
    assert "sh" not in install and "bash" not in install and "-c" not in install


def test_prepare_node_stops_reading_at_the_first_source_that_exists(tmp_path):
    runner = node_runner({".nvmrc": "27", ".node-version": "26"})
    ctx = copy_context(tmp_path, runner)

    node_version.prepare_node(ctx, "HEAD", None)

    assert [call.args[-1] for call in runner.matching(is_node_read)] == ["HEAD:.nvmrc"]
    assert runner.matching(is_node_install)[0].args[-1] == "27"


def test_prepare_node_uses_the_default_when_the_project_declares_nothing(tmp_path):
    runner = node_runner({})
    ctx = copy_context(tmp_path, runner)

    node_version.prepare_node(ctx, "HEAD", None)

    assert [call.args[-1] for call in runner.matching(is_node_read)] == [
        "HEAD:.nvmrc",
        "HEAD:.node-version",
        "HEAD:package.json",
    ]
    assert runner.matching(is_node_install)[0].args[-1] == DEFAULT


def test_prepare_node_reads_the_given_ref(tmp_path):
    runner = node_runner({})
    ctx = copy_context(tmp_path, runner)

    node_version.prepare_node(ctx, "origin/feature/x", None)

    assert runner.matching(is_node_read)[0].args[-1] == "origin/feature/x:.nvmrc"


@pytest.mark.parametrize("value", MALICIOUS_VALUES[:-1])
def test_prepare_node_with_an_invalid_version_fails_and_runs_no_install(tmp_path, value):
    runner = node_runner({".nvmrc": value})
    ctx = copy_context(tmp_path, runner)

    failure = node_version.prepare_node(ctx, "HEAD", None)

    assert failure is not None and ".nvmrc" in failure
    assert runner.matching(is_node_install) == []
    assert [call for call in runner.calls if "sh" in call.args or "bash" in call.args] == []


def test_prepare_node_reports_a_failed_install_with_the_preparation_message(tmp_path):
    runner = node_runner({}, install_code=INSTALL_FAILED_CODE)
    ctx = copy_context(tmp_path, runner)

    failure = node_version.prepare_node(ctx, "HEAD", None)

    assert failure == experiments.PREPARATION_FAILED_MESSAGE.format(step="node", code=INSTALL_FAILED_CODE)


def test_prepare_node_records_one_node_step_in_the_collector(tmp_path):
    from test_sandbox_experiments import make_collector

    runner = node_runner({})
    ctx = copy_context(tmp_path, runner)
    collector = make_collector()

    node_version.prepare_node(ctx, "HEAD", collector)

    assert [(step.step, step.result) for step in collector.steps] == [("node", "ok")]


def test_prepare_node_records_a_failed_node_step_for_an_invalid_version(tmp_path):
    from test_sandbox_experiments import make_collector

    runner = node_runner({".nvmrc": "node"})
    ctx = copy_context(tmp_path, runner)
    collector = make_collector()

    node_version.prepare_node(ctx, "HEAD", collector)

    assert [(step.step, step.result) for step in collector.steps] == [("node", "failed")]


EVEN_LINE_MODULO = 2
RETIRED_NODE_LINE = "20"


def test_default_spec_is_an_even_lts_line_and_never_node_20():
    default_major = int(node_version.DEFAULT_NODE_SPEC.split(".")[0])

    assert not node_version.DEFAULT_NODE_SPEC.startswith(RETIRED_NODE_LINE)
    assert default_major % EVEN_LINE_MODULO == 0


def test_detect_spec_without_sources_returns_the_default_spec():
    assert node_version.detect_spec(reader({})) == node_version.DEFAULT_NODE_SPEC


def test_default_spec_is_accepted_unchanged_by_the_validator():
    validated = node_version.validate_spec(node_version.DEFAULT_NODE_SPEC, "default")

    assert validated == node_version.DEFAULT_NODE_SPEC


def test_default_spec_is_a_bare_major_number():
    assert node_version.DEFAULT_NODE_SPEC.isdigit()
