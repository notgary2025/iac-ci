import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.core.models import FolderConfig
from src.domain.cmd_builder.cmd_resolver import resolve_commands
from src.domain.cmd_builder.script_generator import ScriptParams, render
from src.platform.aws.sops import encrypt_file


@pytest.mark.parametrize("verb", ["plan", "drift", "validate", "report"])
def test_script_is_generated_for_each_safe_verb(verb):
    script = render(ScriptParams(verb=verb, execution_target="lambda", folder="folder with spaces"))
    assert "set -euo pipefail" in script
    assert "trap upload_artifacts EXIT" in script
    assert "curl --fail-with-body --show-error --retry 3" in script
    assert "cd 'folder with spaces'" in script


def test_drift_exit_two_is_normalized_and_adversarial_flags_are_quoted_through_resolver():
    resolved = resolve_commands("drift", FolderConfig(account_alias="target", execution_target="codebuild", extra_flags=("-var=x; rm -rf /", "$(bad)")))
    script = render(ScriptParams(verb=resolved.verb, execution_target=resolved.execution_target, normalize_drift=resolved.normalize_drift, extra_flags=resolved.extra_flags))
    assert 'if [ "$status" -eq 2 ] && [ true = true ]; then' in script
    assert "export PATH=/usr/local/bin:$PATH" in script
    assert "'$(bad)'" in script
    assert "'-var=x; rm -rf /'" in script


def test_sops_uses_minimal_environment_and_wipes_plaintext(tmp_path, monkeypatch):
    plaintext = tmp_path / "secrets.json"
    plaintext.write_text("secret")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "lambda-identity")
    captured = {}

    def runner(command, **kwargs):
        captured.update(kwargs)
        Path(command[3]).write_text("encrypted")
        return SimpleNamespace(returncode=0, stderr="")

    encrypted = encrypt_file(str(plaintext), "arn:aws:kms:region:account:key/id", runner)
    assert Path(encrypted).read_text() == "encrypted"
    assert captured["env"]["AWS_ACCESS_KEY_ID"] == "lambda-identity"
    assert captured["env"]["SOPS_KMS_ARN"].endswith("key/id")
    assert not plaintext.exists()
def test_sops_wipes_plaintext_when_runner_fails(tmp_path):
    plaintext = tmp_path / "secrets.json"
    plaintext.write_text("secret")
    with pytest.raises(RuntimeError, match="sops encryption failed"):
        encrypt_file(str(plaintext), "key", lambda *_args, **_kwargs: SimpleNamespace(returncode=1, stderr="no"))
    assert not plaintext.exists()
