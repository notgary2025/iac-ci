"""End-to-end outer-input coverage for the webhook's safe lane."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from src.core.models import RepoSettings
from src.services.resolve.handler import handler as parse_command
from src.services.resolve import validate_and_resolve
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
    monkeypatch.setattr(webhook, "shallow_clone", lambda *_args, **_kwargs: clone_dir)
    monkeypatch.setattr(webhook, "cleanup_clone", lambda _: None)
    monkeypatch.setattr(webhook.boto3, "client", lambda *_: client)
    return started


def test_webhook_prepares_real_safe_lane_input_and_validate_resolves_it(tmp_path, monkeypatch):
    started = _wire_webhook(monkeypatch, _repository(tmp_path))
    assert webhook.handler(_event(), None)["statusCode"] == 200
    outer_input = json.loads(started[0]["input"])
    assert outer_input["folder_configs"]["infra/vpc"]["account_alias"] == "target"
    assert outer_input["upstream_urls"] == SETTINGS.upstream_urls

    parsed = parse_command(outer_input, None)
    monkeypatch.setenv("LOCKS_TABLE_NAME", "locks")
    monkeypatch.setattr(validate_and_resolve.boto3, "resource", lambda *_: SimpleNamespace(Table=lambda _: object()))
    monkeypatch.setattr(validate_and_resolve.run_lock, "acquire", lambda *_: None)
    resolved = validate_and_resolve.handler(parsed, None)
    assert resolved["map_items"][0]["folder"] == "infra/vpc"
    parsed["action"] = "apply"
    with pytest.raises(ValueError, match="unsafe action"):
        validate_and_resolve.handler(parsed, None)


@pytest.mark.parametrize("command, expected", [
    ("tf plan infra/missing", "unknown folder: infra/missing"),
    ("tf plan infra/vpc", "upstream_urls missing a valid URL for infracost"),
])
def test_webhook_rejects_bad_repository_configuration_with_bounded_pr_reply(tmp_path, monkeypatch, command, expected):
    settings = SETTINGS if "missing" in command else RepoSettings(**{**SETTINGS.__dict__, "upstream_urls": {"tofu": "https://downloads.example/tofu"}})
    monkeypatch.setattr(webhook, "get_repo_settings", lambda _: settings)
    replies: list[str] = []
    class Client:
        def __init__(self, _token): pass
        def create_comment(self, _repo, _pr, body): replies.append(body)
    monkeypatch.setattr(webhook, "GitHubClient", Client)
    _wire_webhook(monkeypatch, _repository(tmp_path))
    monkeypatch.setattr(webhook, "get_repo_settings", lambda _: settings)
    response = webhook.handler(_event(command), None)
    assert response["statusCode"] == 422
    assert expected in replies[0]
    assert len(replies[0]) <= 520


def test_webhook_rejects_malformed_folder_config_before_starting(tmp_path, monkeypatch):
    clone_dir = _repository(tmp_path)
    (tmp_path / "infra" / "vpc" / ".iac_ci" / "config.yaml").write_text("account_alias: target\ntf_runtime: evil:1.0.0\n")
    started = _wire_webhook(monkeypatch, clone_dir)
    replies: list[str] = []
    class Client:
        def __init__(self, _token): pass
        def create_comment(self, _repo, _pr, body): replies.append(body)
    monkeypatch.setattr(webhook, "GitHubClient", Client)
    response = webhook.handler(_event(), None)
    assert response["statusCode"] == 422
    assert replies == ["iac-ci did not start: invalid configuration for folder: infra/vpc"]
    assert started == []
