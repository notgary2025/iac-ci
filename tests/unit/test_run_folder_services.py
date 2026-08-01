import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.core.errors import MalformedResultError, PayloadTooLargeError, PollDeadlineExceededError, TriggerMismatchError
from src.domain.engine.prepare import prepare_and_submit
from src.domain.engine.result import ExecutionResult, parse_result
from src.domain.engine.summary import MAX_SUMMARY_BYTES, bounded_summary
from src.domain.formatters.artifacts import folder_comment
from src.services.run_folder import collect, poll_done
from src.services.run_folder import prepare_and_submit as prepare_handler


def _rendered_state_machine() -> dict[str, str]:
    """Parse the states passed to Terraform's jsonencode ASL definition."""
    definition = (Path(__file__).parents[2] / "infra/deploy/modules/run_folder/step_function.tf").read_text()
    encoded = re.search(r"definition = jsonencode\(\{(?P<definition>.*?)\n  \}\)\n\}", definition, re.DOTALL)
    assert encoded is not None
    return {
        match.group("name"): match.group("body")
        for match in re.finditer(r"^      (?P<name>\w+) = \{(?P<body>.*?)^      \}", encoded.group("definition"), re.DOTALL | re.MULTILINE)
    }


def _state_next(state: str) -> str:
    next_state = re.search(r'^\s+Next\s+= "(?P<next>\w+)"', state, re.MULTILINE)
    assert next_state is not None
    return next_state.group("next")


def test_prepare_encrypts_packages_uploads_then_submits_and_wipes_plaintext():
    calls = []

    def encrypt(path):
        calls.append(("encrypt", path))
        encrypted = f"{path}.enc"
        Path(encrypted).write_text("encrypted")
        return encrypted

    def package(path):
        calls.append(("package", path))
        assert Path(path).exists()
        return "archive.zip"

    prepare_and_submit(
        payload={"trigger_id": "run"}, secrets={"token": "secret"},
        encrypt=encrypt, package=package,
        upload=lambda archive: calls.append(("upload", archive)),
        submit=lambda payload: calls.append(("submit", payload)),
    )

    assert [call[0] for call in calls] == ["encrypt", "package", "upload", "submit"]
    assert not Path(calls[0][1]).exists()


def test_prepare_wipes_plaintext_when_upload_fails():
    plaintext = []

    def encrypt(path):
        plaintext.append(path)
        return path

    with pytest.raises(RuntimeError, match="upload"):
        prepare_and_submit(
            payload={"trigger_id": "run"}, secrets={}, encrypt=encrypt,
            package=lambda _: "archive.zip", upload=lambda _: (_ for _ in ()).throw(RuntimeError("upload")),
            submit=Mock(),
        )
    assert not Path(plaintext[0]).exists()


def test_prepare_rejects_oversize_payload_before_adapters():
    adapter = Mock()
    with pytest.raises(PayloadTooLargeError):
        prepare_and_submit(
            payload={"body": "x" * 131_073}, secrets={}, encrypt=adapter,
            package=adapter, upload=adapter, submit=adapter,
        )
    adapter.assert_not_called()


def test_poll_done_deadline_raises(monkeypatch):
    monkeypatch.setattr(poll_done, "get_json", lambda *_: None)
    times = iter((0, 1))
    monkeypatch.setattr(poll_done.time, "monotonic", lambda: next(times))
    with pytest.raises(PollDeadlineExceededError):
        poll_done.handler({"exec_id": "run", "budget": 1, "attempt": 0}, object())


def test_poll_done_returns_parsed_marker(monkeypatch):
    monkeypatch.setenv("DONE_BUCKET_NAME", "done")
    monkeypatch.setenv("PACKAGE_BUCKET_NAME", "packages")
    monkeypatch.setattr(poll_done, "get_json", lambda *_: {"trigger_id": "run", "status": "succeeded", "steps": [{"name": "x"}], "error": None})
    assert poll_done.handler({"exec_id": "run", "budget": 1, "attempt": 1}, object()) == {"exec_id": "run", "attempt": 1, "succeeded": True, "error": None, "credential_expired": False, "steps": [{"name": "x"}], "pointers": {"artifacts": "s3://packages/run/artifacts", "done": "s3://done/run/done"}}


def test_done_marker_honors_engine_failed_status_without_error():
    marker = {
        "trigger_id": "run",
        "status": "failed",
        "steps": [{"step_name": "tofu plan", "status": "failed", "output": "ExpiredToken: credential expired"}],
    }
    result = parse_result(marker, "run")
    assert not result.succeeded
    assert result.credential_expired


def test_credential_expiry_is_detected_only_from_failed_steps():
    result = parse_result({"trigger_id": "run", "status": "failed", "steps": [{"status": "succeeded", "output": "ExpiredToken"}, {"status": "failed", "output": "security token included in the request is expired"}]}, "run")
    assert result.credential_expired


def test_successful_marker_with_ordinary_credential_output_is_not_expired():
    result = parse_result({"trigger_id": "run", "status": "succeeded", "steps": [{"status": "succeeded", "output": "credential rotation policy applied"}]}, "run")
    assert not result.credential_expired


def test_done_marker_rejects_trigger_mismatch():
    with pytest.raises(TriggerMismatchError, match="trigger_id mismatch"):
        parse_result({"trigger_id": "other", "steps": [{}]}, "run")


@pytest.mark.parametrize("marker, error", [
    ({"trigger_id": "run", "steps": []}, "malformed"),
    ({"trigger_id": "run", "status": "succeeded", "steps": "bad"}, "malformed"),
])
def test_done_marker_rejects_malformed_shapes(marker, error):
    with pytest.raises(MalformedResultError, match=error):
        parse_result(marker, "run")


def test_poll_done_ignores_abandoned_marker_then_returns_current_marker(monkeypatch):
    monkeypatch.setenv("DONE_BUCKET_NAME", "done")
    monkeypatch.setenv("PACKAGE_BUCKET_NAME", "packages")
    markers = iter((
        {"trigger_id": "abandoned", "status": "failed", "steps": []},
        {"trigger_id": "run", "status": "succeeded", "steps": []},
    ))
    monkeypatch.setattr(poll_done, "get_json", lambda *_: next(markers))
    monkeypatch.setattr(poll_done.time, "sleep", lambda _: None)
    assert poll_done.handler({"exec_id": "run", "budget": 1, "attempt": 0}, object())["succeeded"]


def test_codebuild_fallback_is_terminal_failure():
    result = parse_result({"trigger_id": "run", "status": "failed", "steps": [], "error": "codebuild_failed_without_result"}, "run")
    assert result == ExecutionResult("run", False, [], "codebuild_failed_without_result")


def test_rendered_retry_choice_requires_failed_expiry_and_first_attempt():
    states = _rendered_state_machine()
    retry_choice = states["RetryOnCredentialExpiry"]
    predicates = re.findall(r'Variable = "\$\.result\.(\w+)",\s+(BooleanEquals|NumericLessThan) = (\w+)', retry_choice)
    assert predicates == [
        ("succeeded", "BooleanEquals", "false"),
        ("credential_expired", "BooleanEquals", "true"),
        ("attempt", "NumericLessThan", "1"),
    ]
    assert _state_next(retry_choice) == "IncrementAttempt"
    assert _state_next(states["IncrementAttempt"]) == "PrepareAndSubmit"
    assert _state_next(states["PollDone"]) == "RetryOnCredentialExpiry"

    def follows_retry_lane(result):
        return all(
            (result[field] is (value == "true")) if comparison == "BooleanEquals" else result[field] < int(value)
            for field, comparison, value in predicates
        )

    for succeeded in (False, True):
        for credential_expired in (False, True):
            for attempt in (0, 1):
                result = {"succeeded": succeeded, "credential_expired": credential_expired, "attempt": attempt}
                assert follows_retry_lane(result) is (not succeeded and credential_expired and attempt == 0)


def test_state_machine_follows_rendered_retry_transitions(monkeypatch, tmp_path):
    states = _rendered_state_machine()
    retry_choice = states["RetryOnCredentialExpiry"]
    retry_next = _state_next(retry_choice)
    default = re.search(r'^\s+Default = "(?P<next>\w+)"', retry_choice, re.MULTILINE)
    assert default is not None

    def follow_retry(result):
        if not result["succeeded"] and result["credential_expired"] and result["attempt"] < 1:
            return retry_next
        return default.group("next")

    monkeypatch.setenv("PACKAGE_BUCKET_NAME", "packages")
    monkeypatch.setenv("DONE_BUCKET_NAME", "done")
    monkeypatch.setenv("TMP_BUCKET_NAME", "tmp")
    monkeypatch.setenv("KMS_KEY_ARN", "kms")
    monkeypatch.setenv("ENGINE_INIT_LAMBDA_NAME", "engine")
    monkeypatch.setattr(prepare_handler.boto3, "Session", lambda: SimpleNamespace(get_credentials=lambda: None))
    monkeypatch.setattr(prepare_handler, "load_account_alias", lambda _: SimpleNamespace(account_id="123", role_name="target", external_id=None, max_ttl=3600))
    assumed_sessions = []
    monkeypatch.setattr(prepare_handler.sts, "assume_role", lambda *_, **kwargs: assumed_sessions.append(kwargs["session_name"]) or {"AWS_ACCESS_KEY_ID": "target"})
    monkeypatch.setattr(prepare_handler.s3, "presign_get", lambda *args: f"get://{args[1]}")
    monkeypatch.setattr(prepare_handler.s3, "presign_put", lambda *args: f"put://{args[1]}")
    monkeypatch.setattr(prepare_handler.sops, "encrypt_file", lambda path, _: path)
    monkeypatch.setattr(prepare_handler, "build_package", lambda *_: str(tmp_path / "package.zip"))
    monkeypatch.setattr(prepare_handler.s3, "upload_file", lambda *_: None)
    monkeypatch.setattr(prepare_handler.engine, "invoke_init_job", lambda *_: None)
    markers = iter((
        {"trigger_id": "run", "status": "failed", "steps": [{"status": "failed", "output": "ExpiredToken"}]},
        {"trigger_id": "run", "status": "succeeded", "steps": [{"step_name": "plan", "status": "succeeded"}]},
    ))
    monkeypatch.setattr(poll_done, "get_json", lambda _bucket, key: {**next(markers), "trigger_id": key.rsplit("/", 1)[0]})

    state = {"action": "plan", "run_id": "run", "folder": str(tmp_path), "budget": 1, "attempt": 0, "upstream_urls": {"tofu": "https://tofu", "tfsec": "https://tfsec", "infracost": "https://infracost"}, "folder_config": {"account_alias": "target"}}
    state["result"] = prepare_handler.handler(state, object())
    poll_input = {"exec_id": state["result"]["exec_id"], "budget": state["budget"], "attempt": state["result"]["attempt"]}
    state["result"] = poll_done.handler(poll_input, object())
    assert state["result"]["credential_expired"] and not state["result"]["succeeded"]
    assert _state_next(states["PollDone"]) == "RetryOnCredentialExpiry"
    assert follow_retry(state["result"]) == "IncrementAttempt"
    assert _state_next(states[follow_retry(state["result"])]) == "PrepareAndSubmit"
    retry_state = {key: state[key] for key in ("action", "run_id", "folder", "budget", "upstream_urls", "folder_config")}
    retry_state["attempt"] = state["result"]["attempt"] + 1
    retry_result = prepare_handler.handler(retry_state, object())
    assert retry_result["exec_id"] != poll_input["exec_id"]
    assert retry_result["attempt"] == 1
    assert len(assumed_sessions) == 2
    state["result"] = poll_done.handler({"exec_id": retry_result["exec_id"], "budget": 1, "attempt": 1}, object())
    collect_input = {key: state["result"][key] for key in ("exec_id", "succeeded", "steps", "error", "pointers")}
    assert collect.handler(collect_input, object()) == {"succeeded": True, "error": None, "pointers": {"artifacts": f"s3://packages/{state['result']['exec_id']}/artifacts", "done": f"s3://done/{state['result']['exec_id']}/done"}}


def test_collect_output_is_bounded_and_keeps_pointers_only():
    output = collect.handler({"exec_id": "run", "succeeded": False, "error": "failed", "pointers": {"log": "s3://bucket/log"}}, object())
    assert output == {"succeeded": False, "error": "failed", "pointers": {"log": "s3://bucket/log"}}
    assert len(json.dumps(output).encode()) < MAX_SUMMARY_BYTES
    assert len(json.dumps(bounded_summary(ExecutionResult("run", True, []), {"log": "x" * (MAX_SUMMARY_BYTES - 100)}), separators=(",", ":")).encode()) < MAX_SUMMARY_BYTES
    with pytest.raises(ValueError, match="summary exceeds"):
        bounded_summary(ExecutionResult("run", True, []), {"log": "x" * MAX_SUMMARY_BYTES})


def test_collect_passes_credential_expiry_from_poll_shape_to_renderer():
    states = _rendered_state_machine()
    assert '"credential_expired.$" = "$.result.credential_expired"' in states["Collect"]
    poll_done_result = {"exec_id": "run", "succeeded": False, "credential_expired": True, "steps": [], "error": "ExpiredToken", "pointers": {}}
    outcome = collect.handler(poll_done_result, object())
    assert outcome["credential_expired"] is True
    assert "Credentials expired" in folder_comment("infra/a", outcome, {})
