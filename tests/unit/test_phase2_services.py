"""Behavior tests for safe resolution, bounded artifact reads, and render cleanup."""
from io import BytesIO
from types import SimpleNamespace

import pytest

from src.core.errors import ConfigResolutionError, LockHeldError
from src.platform.aws import s3
from src.services.render import handler as render
from src.services.resolve import validate_and_resolve as resolve


def _safe_event():
    return {
        "action": "plan", "folders": ["infra/a"], "all_flag": False,
        "webhook_info": {"repo_name": "org/repo", "trigger_id": "trigger", "pr_number": 7, "comment_body": "tf plan infra/a"},
        "settings": {"git_url": "https://example/repo.git", "ssm_iac_ci_github_token": "/token", "upstream_urls": {"tofu": "https://example/tofu"}},
    }


def test_resolve_consumes_parse_preserved_settings_contract_and_builds_inner_map_item(monkeypatch):
    monkeypatch.setenv("LOCKS_TABLE_NAME", "locks")
    monkeypatch.setattr(resolve.boto3, "resource", lambda *_: SimpleNamespace(Table=lambda _: object()))
    monkeypatch.setattr(resolve.boto3, "client", lambda *_: SimpleNamespace(get_parameter=lambda **_: {"Parameter": {"Value": "token"}}))
    monkeypatch.setattr(resolve, "shallow_clone", lambda *_args, **_kwargs: "clone")
    monkeypatch.setattr(resolve, "cleanup_clone", lambda _: None)
    monkeypatch.setattr(resolve, "resolve_outer_state", lambda *_: {"folder_configs": {"infra/a": {"account_alias": "target"}}, "upstream_urls": {"tofu": "https://example/tofu"}})
    monkeypatch.setattr(resolve.run_lock, "acquire", lambda *_: None)
    result = resolve.handler(_safe_event(), None)
    item = result["map_items"][0]
    assert item["action"] == "plan" and item["folder_config"]["account_alias"] == "target"
    assert item["upstream_urls"] == {"tofu": "https://example/tofu"}


def test_resolve_held_lock_is_skipped_with_reply(monkeypatch):
    monkeypatch.setenv("LOCKS_TABLE_NAME", "locks")
    monkeypatch.setattr(resolve.boto3, "resource", lambda *_: SimpleNamespace(Table=lambda _: object()))
    monkeypatch.setattr(resolve.boto3, "client", lambda *_: SimpleNamespace(get_parameter=lambda **_: {"Parameter": {"Value": "token"}}))
    monkeypatch.setattr(resolve, "shallow_clone", lambda *_args, **_kwargs: "clone")
    monkeypatch.setattr(resolve, "cleanup_clone", lambda _: None)
    monkeypatch.setattr(resolve, "resolve_outer_state", lambda *_: {"folder_configs": {"infra/a": {"account_alias": "target"}}, "upstream_urls": {"tofu": "https://example/tofu"}})
    monkeypatch.setattr(resolve.run_lock, "acquire", lambda *_: (_ for _ in ()).throw(LockHeldError("run already in progress (exec other)")))
    result = resolve.handler(_safe_event(), None)
    assert result["map_items"] == []
    assert result["skipped"] == [{"folder": "infra/a", "status": "in_progress", "reply": "Run already in progress (exec other)."}]


def test_resolve_rejects_tampered_apply():
    event = _safe_event(); event["action"] = "apply"
    with pytest.raises(ValueError, match="unsafe"):
        resolve.handler(event, None)


def test_resolve_propagates_config_resolution_error_for_state_machine_catch(monkeypatch):
    monkeypatch.setattr(resolve.boto3, "client", lambda *_: SimpleNamespace(get_parameter=lambda **_: {"Parameter": {"Value": "token"}}))
    monkeypatch.setattr(resolve, "shallow_clone", lambda *_args, **_kwargs: "clone")
    cleaned = []
    monkeypatch.setattr(resolve, "cleanup_clone", cleaned.append)
    monkeypatch.setattr(resolve, "resolve_outer_state", lambda *_: (_ for _ in ()).throw(ConfigResolutionError("unknown folder: infra/missing")))
    with pytest.raises(ConfigResolutionError, match="unknown folder"):
        resolve.handler(_safe_event(), None)
    assert cleaned == ["clone"]


def test_legacy_event_data_formatters_are_gone():
    from pathlib import Path
    legacy = {"base.py", "cost_report.py", "drift.py", "infracost.py", "summary.py", "tf_fmt.py", "tf_init.py", "tf_plan.py", "tf_validate.py", "tfsec.py"}
    assert not legacy.intersection(path.name for path in Path("src/domain/formatters").glob("*.py"))


class _S3:
    def list_objects_v2(self, **_): return {"Contents": [{"Key": "run/ok.txt", "Size": 2}, {"Key": "run/big.txt", "Size": 9}, {"Key": "run/bad.bin", "Size": 2}]}
    def get_object(self, Bucket, Key):
        if Key.endswith("bad.bin"): return {"ContentType": "image/png", "Body": BytesIO(b"xx")}
        return {"ContentType": "text/plain; charset=utf-8", "Body": BytesIO(b"ok")}


def test_list_text_prefix_allows_text_and_rejects_size_and_content_type(monkeypatch):
    monkeypatch.setattr(s3.boto3, "client", lambda *_: _S3())
    assert s3.list_text_prefix("tmp", "run/", 4, frozenset({"text/plain", "application/json"})) == {"ok.txt": "ok", "big.txt": "[artifact rejected: exceeds size limit]", "bad.bin": "[artifact rejected: unsupported content type]"}


def _render_event():
    return {"webhook_info": {"repo_name": "org/repo", "pr_number": 7}, "settings": {"ssm_iac_ci_github_token": "/token"}, "outcomes": [{"folder": "good", "execution_id": "one", "succeeded": True}, {"folder": "bad", "execution_id": "two", "status": "infrastructure_error", "error": "engine"}]}


@pytest.mark.parametrize("failing", [False, True])
def test_render_releases_each_launched_lock_on_success_and_comment_failure(monkeypatch, failing):
    monkeypatch.setenv("LOCKS_TABLE_NAME", "locks"); monkeypatch.setenv("TMP_BUCKET_NAME", "tmp")
    monkeypatch.setattr(render.boto3, "client", lambda *_: SimpleNamespace(get_parameter=lambda **_: {"Parameter": {"Value": "token"}}))
    monkeypatch.setattr(render.boto3, "resource", lambda *_: SimpleNamespace(Table=lambda _: object()))
    monkeypatch.setattr(render, "list_text_prefix", lambda *_: {})
    monkeypatch.setattr(render, "GitHubClient", lambda _: object())
    calls = []
    monkeypatch.setattr(render.run_lock, "release", lambda _, __, folder, execution_id: calls.append((folder, execution_id)))
    def upsert(*args):
        if failing and args[-1] == "folder-good": raise RuntimeError("github down")
        return 1
    monkeypatch.setattr(render, "_upsert", upsert)
    if failing:
        with pytest.raises(RuntimeError, match="github"):
            render.handler(_render_event(), None)
        assert calls == [("good", "one")]
    else:
        render.handler(_render_event(), None)
        assert calls == [("good", "one"), ("bad", "two")]


def test_render_upserts_disabled_notice_and_cleans_duplicate_tags(monkeypatch):
    class Client:
        def find_comments_by_tag(self, *_): return [1, 2]
        def delete_comment(self, *args): deleted.append(args[-1])
        def upsert_comment(self, *args): bodies.append(args[2]); return 1
    deleted, bodies = [], []
    monkeypatch.setattr(render.boto3, "client", lambda *_: SimpleNamespace(get_parameter=lambda **_: {"Parameter": {"Value": "token"}}))
    monkeypatch.setattr(render, "GitHubClient", lambda _: Client())
    result = render.handler({"webhook_info": {"repo_name": "org/repo", "pr_number": 7}, "settings": {"ssm_iac_ci_github_token": "/token"}, "disabled_action": "apply"}, None)
    assert result["rendered"] and deleted == [2] and "Apply disabled" in bodies[0]


def test_render_posts_locked_reply_without_artifact_read_or_release(monkeypatch):
    monkeypatch.setenv("LOCKS_TABLE_NAME", "locks"); monkeypatch.setenv("TMP_BUCKET_NAME", "tmp")
    monkeypatch.setattr(render.boto3, "client", lambda *_: SimpleNamespace(get_parameter=lambda **_: {"Parameter": {"Value": "token"}}))
    monkeypatch.setattr(render.boto3, "resource", lambda *_: SimpleNamespace(Table=lambda _: object()))
    monkeypatch.setattr(render, "GitHubClient", lambda _: object())
    monkeypatch.setattr(render, "list_text_prefix", lambda *_: pytest.fail("locked folder must not read artifacts"))
    monkeypatch.setattr(render.run_lock, "release", lambda *_: pytest.fail("locked folder must not release lock"))
    comments = []; monkeypatch.setattr(render, "_upsert", lambda *_args: comments.append(_args[3]) or 1)
    render.handler({"webhook_info": {"repo_name": "org/repo", "pr_number": 7}, "settings": {"ssm_iac_ci_github_token": "/token"}, "skipped": [{"folder": "busy", "status": "in_progress", "reply": "Run already in progress (exec other)."}]}, None)
    assert "Run already in progress" in comments[0] and "| busy | in progress |" in comments[1]


def test_render_uses_retry_execution_self_reported_id_for_artifact_prefix(monkeypatch):
    monkeypatch.setenv("LOCKS_TABLE_NAME", "locks"); monkeypatch.setenv("TMP_BUCKET_NAME", "tmp")
    monkeypatch.setattr(render.boto3, "client", lambda *_: SimpleNamespace(get_parameter=lambda **_: {"Parameter": {"Value": "token"}}))
    monkeypatch.setattr(render.boto3, "resource", lambda *_: SimpleNamespace(Table=lambda _: object()))
    monkeypatch.setattr(render, "GitHubClient", lambda _: object())
    stale_outer_id = "run.deadbeef.0"
    retry_exec_id = "run.deadbeef.1"
    listed_prefixes = []
    comments = []
    monkeypatch.setattr(render, "list_text_prefix", lambda _bucket, prefix, *_: listed_prefixes.append(prefix) or {"plan.txt": "Plan: 1 to add, 0 to change, 0 to destroy"})
    monkeypatch.setattr(render.run_lock, "release", lambda *_: None)
    monkeypatch.setattr(render, "_upsert", lambda *_args: comments.append((_args[3], _args[4])) or 1)

    render.handler({
        "webhook_info": {"repo_name": "org/repo", "pr_number": 7},
        "settings": {"ssm_iac_ci_github_token": "/token"},
        "outcomes": [{"folder": "infra/vpc", "execution_id": stale_outer_id, "output": {"exec_id": retry_exec_id, "status": "succeeded"}}],
    }, None)

    assert listed_prefixes == [f"{retry_exec_id}/"]
    folder_body = next(body for body, suffix in comments if suffix == "folder-infra/vpc")
    assert folder_body.strip()


def test_render_posts_bounded_config_error_feedback_from_normalized_outcome(monkeypatch):
    monkeypatch.setenv("LOCKS_TABLE_NAME", "locks"); monkeypatch.setenv("TMP_BUCKET_NAME", "tmp")
    monkeypatch.setattr(render.boto3, "client", lambda *_: SimpleNamespace(get_parameter=lambda **_: {"Parameter": {"Value": "token"}}))
    monkeypatch.setattr(render.boto3, "resource", lambda *_: SimpleNamespace(Table=lambda _: object()))
    monkeypatch.setattr(render, "GitHubClient", lambda _: object())
    monkeypatch.setattr(render, "list_text_prefix", lambda *_: pytest.fail("config error has no execution artifacts"))
    monkeypatch.setattr(render.run_lock, "release", lambda *_: pytest.fail("config error has no launched lock"))
    comments = []
    monkeypatch.setattr(render, "_upsert", lambda *_args: comments.append((_args[3], _args[4])) or 1)
    error = "unknown folder: infra/missing" + "x" * 600
    result = render.handler({"webhook_info": {"repo_name": "org/repo", "pr_number": 7}, "settings": {"ssm_iac_ci_github_token": "/token"}, "outcomes": [{"folder": "config", "status": "infrastructure_error", "error": error}], "skipped": []}, None)
    assert result["rendered"]
    assert comments[0] == (f"## IaC CI configuration error\n\n❌ iac-ci did not start: {error[:465]}", "folder-config")
    assert len(comments[0][0]) <= 520
    assert "| config | failed | not run | n/a |" in comments[1][0] and comments[1][1] == "summary"
