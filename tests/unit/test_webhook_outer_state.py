"""End-to-end outer-input coverage for the webhook's safe lane."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from src.core.models import RepoSettings
from src.services.resolve.handler import handler as parse_command
from src.services.resolve import validate_and_resolve
from src.services.run_folder import prepare_and_submit
from src.services.webhook import handler as webhook


SETTINGS = RepoSettings(
    trigger_id="trigger",
    repo_name="org/repo",
    git_url="https://github.example/org/repo.git",
    secret="secret",
    ssm_iac_ci_github_token="/token",
    upstream_urls={
        "tofu": "https://downloads.example/tofu",
        "tfsec": "https://downloads.example/tfsec",
        "infracost": "https://downloads.example/infracost",
    },
)


def _event(command: str = "tf plan infra/vpc") -> dict[str, object]:
    return {
        "trigger_id": "trigger",
        "headers": {"X-GitHub-Event": "issue_comment"},
        "body": json.dumps({
            "action": "created",
            "comment": {"body": command, "user": {"login": "alice"}},
            "issue": {"number": 7, "pull_request": {"url": "https://api.github.example/pr/7"}},
            "repository": {"full_name": "org/repo"},
        }),
    }


def _repository(tmp_path) -> str:
    (tmp_path / ".iac_ci").mkdir()
    (tmp_path / ".iac_ci" / "config.yaml").write_text("settings:\n  tf_runtime: tofu:1.8.0\n")
    folder = tmp_path / "infra" / "vpc" / ".iac_ci"
    folder.mkdir(parents=True)
    (folder / "config.yaml").write_text("account_alias: target\n")
    return str(tmp_path)


def _wire_webhook(monkeypatch, clone_dir: str):
    started: list[dict] = []
    client = SimpleNamespace(start_execution=lambda **kwargs: started.append(kwargs))
    monkeypatch.setattr(webhook, "get_repo_settings", lambda _: SETTINGS)
    monkeypatch.setattr(webhook, "_fetch_github_token", lambda _: "token")
    monkeypatch.setattr(webhook, "get_pull_request", lambda *_: {"head": {"sha": "abc", "repo": {"full_name": "org/repo"}}, "base": {"repo": {"full_name": "org/repo"}}})
    monkeypatch.setattr(webhook, "get_collaborator_permission", lambda *_: "write")
    monkeypatch.setattr(webhook.boto3, "client", lambda *_: client)
    return started


def test_webhook_starts_thin_safe_lane_and_validate_resolves_it(tmp_path, monkeypatch):
    clone_dir = _repository(tmp_path)
    started = _wire_webhook(monkeypatch, clone_dir)
    assert webhook.handler(_event(), None)["statusCode"] == 200
    outer_input = json.loads(started[0]["input"])
    assert "folder_configs" not in outer_input
    assert outer_input["settings"]["upstream_urls"] == SETTINGS.upstream_urls

    parsed = parse_command(outer_input, None)
    monkeypatch.setenv("LOCKS_TABLE_NAME", "locks")
    monkeypatch.setattr(validate_and_resolve.boto3, "resource", lambda *_: SimpleNamespace(Table=lambda _: object()))
    monkeypatch.setattr(validate_and_resolve.boto3, "client", lambda *_: SimpleNamespace(get_parameter=lambda **_: {"Parameter": {"Value": "token"}}))
    monkeypatch.setattr(validate_and_resolve, "shallow_clone", lambda *_args, **_kwargs: clone_dir)
    monkeypatch.setattr(validate_and_resolve, "cleanup_clone", lambda _: None)
    monkeypatch.setattr(validate_and_resolve.run_lock, "acquire", lambda *_: None)
    resolved = validate_and_resolve.handler(parsed, None)
    assert resolved["map_items"][0]["folder"] == "infra/vpc"
    parsed["action"] = "apply"
    with pytest.raises(ValueError, match="unsafe action"):
        validate_and_resolve.handler(parsed, None)


def test_webhook_does_not_import_clone_or_config_resolution():
    source = __import__("pathlib").Path("src/services/webhook/handler.py").read_text()
    assert "shallow_clone" not in source and "resolve_outer_state" not in source


def test_map_item_execution_id_matches_prepare_for_its_attempt(tmp_path, monkeypatch):
    clone_dir = _repository(tmp_path)
    monkeypatch.setenv("LOCKS_TABLE_NAME", "locks")
    monkeypatch.setattr(validate_and_resolve.boto3, "resource", lambda *_: SimpleNamespace(Table=lambda _: object()))
    monkeypatch.setattr(validate_and_resolve.boto3, "client", lambda *_: SimpleNamespace(get_parameter=lambda **_: {"Parameter": {"Value": "token"}}))
    monkeypatch.setattr(validate_and_resolve, "shallow_clone", lambda *_args, **_kwargs: clone_dir)
    monkeypatch.setattr(validate_and_resolve, "cleanup_clone", lambda _: None)
    monkeypatch.setattr(validate_and_resolve.run_lock, "acquire", lambda *_: None)
    event = {
        "action": "plan", "folders": ["infra/vpc"], "all_flag": False, "run_id": "run",
        "webhook_info": {"repo_name": "org/repo", "trigger_id": "trigger", "pr_number": 7, "comment_body": "tf plan infra/vpc"},
        "settings": {
            "ssm_iac_ci_github_token": "/token", "git_url": "https://example/repo.git",
            "upstream_urls": SETTINGS.upstream_urls,
        },
    }
    item = validate_and_resolve.handler(event, None)["map_items"][0]
    monkeypatch.setenv("PACKAGE_BUCKET_NAME", "packages")
    monkeypatch.setenv("DONE_BUCKET_NAME", "done")
    monkeypatch.setenv("TMP_BUCKET_NAME", "tmp")
    monkeypatch.setenv("KMS_KEY_ARN", "kms")
    monkeypatch.setenv("ENGINE_INIT_LAMBDA_NAME", "engine")
    monkeypatch.setattr(prepare_and_submit.boto3, "Session", lambda: SimpleNamespace(get_credentials=lambda: None))
    monkeypatch.setattr(prepare_and_submit, "load_account_alias", lambda _: SimpleNamespace(account_id="123456789012", role_name="target", external_id=None, max_ttl=3600))
    monkeypatch.setattr(prepare_and_submit.sts, "assume_role", lambda *_args, **_kwargs: {"AWS_ACCESS_KEY_ID": "target"})
    monkeypatch.setattr(prepare_and_submit.s3, "presign_get", lambda *args: f"get://{args[1]}")
    monkeypatch.setattr(prepare_and_submit.s3, "presign_put", lambda *args: f"put://{args[1]}")
    monkeypatch.setattr(prepare_and_submit.sops, "encrypt_file", lambda path, _: path)
    monkeypatch.setattr(prepare_and_submit, "build_package", lambda *_: str(tmp_path / "package.zip"))
    monkeypatch.setattr(prepare_and_submit.s3, "upload_file", lambda *_: None)
    monkeypatch.setattr(prepare_and_submit.engine, "invoke_init_job", lambda *_: None)
    assert prepare_and_submit.handler(item, None)["exec_id"] == item["execution_id"]
