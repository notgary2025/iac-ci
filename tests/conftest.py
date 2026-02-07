"""
Shared fixtures for executor tests.
"""

import os
import pytest


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Ensure each test starts with a clean environment.

    Removes executor-specific env vars that could leak between tests.
    """
    for key in list(os.environ):
        if key.startswith(("IAC_CI_TEST_", "SSM_", "STATEFUL_ID")):
            monkeypatch.delenv(key, raising=False)


@pytest.fixture
def tmp_workdir(tmp_path):
    """Provide a temporary working directory."""
    workdir = tmp_path / "workspace"
    workdir.mkdir()
    return str(workdir)


@pytest.fixture
def sample_buildspec_dict():
    """A minimal valid standard-format buildspec dict."""
    return {
        "version": "1.0",
        "env": {
            "variables": {
                "TMPDIR": "/tmp",
                "MY_VAR": "hello",
            },
        },
        "phases": {
            "pre_build": {
                "on-failure": "ABORT",
                "commands": [
                    "echo pre_build_step_1",
                    "echo pre_build_step_2",
                ],
            },
            "build": {
                "on-failure": "ABORT",
                "commands": [
                    "echo building",
                ],
            },
            "post_build": {
                "on-failure": "CONTINUE",
                "commands": [
                    "echo post_build_cleanup",
                ],
            },
            "finalize": {
                "commands": [
                    "echo finalize_always_runs",
                ],
            },
        },
    }


@pytest.fixture
def legacy_lambda_spec():
    """A legacy Lambda-format command dict."""
    return {
        "prebuild": {
            "cmds": [
                "echo installing",
            ],
        },
        "build": {
            "cmds": [
                "echo running",
            ],
        },
        "postbuild": {
            "cmds": [
                "echo cleaning",
            ],
        },
    }
