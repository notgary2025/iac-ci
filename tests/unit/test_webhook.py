"""Tests for webhook handling — event source detection, normalization, and handler."""

import base64
import hashlib
import hmac
import json
from unittest.mock import MagicMock, patch

import pytest

from src.common.models import RepoSettings
from src.webhook.validate import verify_signature
from src.webhook.parse_event import (
    NormalizedEvent,
    detect_event_source,
    extract_normalized_event,
    parse_github_event,
)


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

GITHUB_PAYLOAD = {
    "action": "created",
    "comment": {
        "body": "plan iac-ci terraform/vpc",
        "user": {"login": "gear"},
    },
    "issue": {
        "number": 42,
        "pull_request": {"url": "..."},
    },
    "repository": {"full_name": "org/repo"},
}

WEBHOOK_SECRET = "test-secret"

FAKE_SETTINGS = RepoSettings(
    trigger_id="trigger1",
    repo_name="org/repo",
    git_url="https://github.com/org/repo.git",
    secret=WEBHOOK_SECRET,
    ssm_iac_ci_github_token="/ssm/token",
    s3_bucket_tmp="my-bucket",
    engine_api_url="https://engine.example.com",
    engine_webhook_secret="engine-secret",
    aws_default_region="us-east-1",
)


def _make_signature(body_bytes: bytes, secret: str = WEBHOOK_SECRET) -> str:
    return "sha256=" + hmac.new(
        secret.encode(), body_bytes, hashlib.sha256
    ).hexdigest()


def _apigw_event(payload: dict, trigger_id: str = "trigger1") -> dict:
    """Build a minimal API Gateway proxy event."""
    body_str = json.dumps(payload)
    return {
        "httpMethod": "POST",
        "pathParameters": {"trigger_id": trigger_id},
        "headers": {
            "X-GitHub-Event": "issue_comment",
            "X-Hub-Signature-256": _make_signature(body_str.encode()),
        },
        "body": body_str,
        "isBase64Encoded": False,
    }


def _sns_event(inner_payload: dict) -> dict:
    """Wrap an inner payload in an SNS Records envelope."""
    return {
        "Records": [
            {
                "EventSource": "aws:sns",
                "Sns": {
                    "Message": json.dumps(inner_payload),
                },
            }
        ]
    }


def _direct_event(payload: dict) -> dict:
    """Direct invocation — just the payload itself (no Records, no httpMethod)."""
    return dict(payload)


# ---------------------------------------------------------------------------
# TestVerifySignature
# ---------------------------------------------------------------------------

class TestVerifySignature:
    def test_valid_signature(self):
        body = b'{"test": "payload"}'
        sig = _make_signature(body)
        assert verify_signature(body, sig, WEBHOOK_SECRET) is True

    def test_invalid_signature(self):
        body = b'{"test": "payload"}'
        assert verify_signature(body, "sha256=bad", WEBHOOK_SECRET) is False

    def test_missing_prefix(self):
        assert verify_signature(b"body", "nope", "secret") is False

    def test_empty_signature(self):
        assert verify_signature(b"body", "", "secret") is False


# ---------------------------------------------------------------------------
# TestDetectEventSource
# ---------------------------------------------------------------------------

class TestDetectEventSource:
    def test_api_gateway_via_http_method(self):
        event = {"httpMethod": "POST", "body": "{}"}
        source, payload = detect_event_source(event)
        assert source == "api_gateway"
        assert payload is event

    def test_api_gateway_via_request_context(self):
        event = {"requestContext": {"requestId": "abc"}, "body": "{}"}
        source, payload = detect_event_source(event)
        assert source == "api_gateway"
        assert payload is event

    def test_sns_string_message(self):
        inner = {"body": "{}", "headers": {}, "trigger_id": "t1"}
        event = _sns_event(inner)
        source, payload = detect_event_source(event)
        assert source == "sns"
        assert payload == inner

    def test_sns_dict_message(self):
        """SNS message is already a dict (pre-parsed by runtime)."""
        inner = {"body": "{}", "headers": {}, "trigger_id": "t1"}
        event = {
            "Records": [{"Sns": {"Message": inner}}]
        }
        source, payload = detect_event_source(event)
        assert source == "sns"
        assert payload is inner

    def test_direct_invocation(self):
        event = {"body": "{}", "headers": {}, "trigger_id": "t1"}
        source, payload = detect_event_source(event)
        assert source == "direct"
        assert payload is event

    def test_records_without_sns_falls_through(self):
        """Records without Sns key (e.g. SQS) should not be treated as SNS."""
        event = {"Records": [{"eventSource": "aws:sqs", "body": "{}"}]}
        source, _ = detect_event_source(event)
        assert source == "direct"


# ---------------------------------------------------------------------------
# TestExtractNormalizedEvent
# ---------------------------------------------------------------------------

class TestExtractNormalizedEvent:
    def test_api_gateway_extracts_fields(self):
        event = _apigw_event(GITHUB_PAYLOAD)
        norm = extract_normalized_event(event)
        assert norm.source == "api_gateway"
        assert norm.trigger_id == "trigger1"
        assert "x-github-event" in norm.headers
        assert norm.headers["x-github-event"] == "issue_comment"
        assert norm.is_base64 is False
        assert json.loads(norm.body) == GITHUB_PAYLOAD

    def test_api_gateway_base64_body(self):
        body_str = json.dumps(GITHUB_PAYLOAD)
        b64_body = base64.b64encode(body_str.encode()).decode()
        event = {
            "httpMethod": "POST",
            "pathParameters": {"trigger_id": "trigger1"},
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": b64_body,
            "isBase64Encoded": True,
        }
        norm = extract_normalized_event(event)
        assert norm.is_base64 is True
        assert base64.b64decode(norm.body).decode() == body_str

    def test_sns_with_explicit_trigger_id(self):
        inner = {
            "trigger_id": "trigger1",
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }
        event = _sns_event(inner)
        norm = extract_normalized_event(event)
        assert norm.source == "sns"
        assert norm.trigger_id == "trigger1"
        assert norm.headers["x-github-event"] == "issue_comment"

    def test_sns_with_path_parameters(self):
        inner = {
            "pathParameters": {"trigger_id": "trigger1"},
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }
        event = _sns_event(inner)
        norm = extract_normalized_event(event)
        assert norm.source == "sns"
        assert norm.trigger_id == "trigger1"

    def test_direct_with_explicit_trigger_id(self):
        event = {
            "trigger_id": "trigger1",
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }
        norm = extract_normalized_event(event)
        assert norm.source == "direct"
        assert norm.trigger_id == "trigger1"
        assert norm.headers["x-github-event"] == "issue_comment"

    def test_missing_trigger_id_returns_empty(self):
        event = {"body": "{}", "headers": {}}
        norm = extract_normalized_event(event)
        assert norm.trigger_id == ""

    def test_headers_lowercased(self):
        event = {
            "httpMethod": "POST",
            "pathParameters": {"trigger_id": "t"},
            "headers": {"X-My-Header": "value", "UPPER": "case"},
            "body": "{}",
        }
        norm = extract_normalized_event(event)
        assert "x-my-header" in norm.headers
        assert "upper" in norm.headers


# ---------------------------------------------------------------------------
# TestParseGitHubEvent (existing tests preserved and expanded)
# ---------------------------------------------------------------------------

class TestParseGitHubEvent:
    def test_ping_ignored(self):
        result = parse_github_event("ping", {}, "trigger1")
        assert result is None

    def test_issue_comment_plan(self):
        result = parse_github_event("issue_comment", GITHUB_PAYLOAD, "trigger1")
        assert result is not None
        assert result.event_type == "issue_comment"
        assert result.pr_number == 42
        assert result.comment_body == "plan iac-ci terraform/vpc"
        assert result.username == "gear"
        assert result.trigger_id == "trigger1"

    def test_issue_comment_non_command(self):
        payload = {
            "action": "created",
            "comment": {"body": "LGTM!", "user": {"login": "gear"}},
            "issue": {"number": 42, "pull_request": {"url": "..."}},
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("issue_comment", payload, "trigger1")
        assert result is None

    def test_issue_comment_not_created(self):
        payload = {
            "action": "edited",
            "comment": {"body": "plan iac-ci terraform/vpc", "user": {"login": "gear"}},
            "issue": {"number": 42, "pull_request": {"url": "..."}},
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("issue_comment", payload, "trigger1")
        assert result is None

    def test_pull_request_opened(self):
        payload = {
            "action": "opened",
            "pull_request": {
                "number": 42,
                "user": {"login": "gear"},
                "head": {"sha": "abc123"},
            },
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("pull_request", payload, "trigger1")
        assert result is not None
        assert result.event_type == "pull_request"
        assert result.pr_number == 42
        assert result.commit_hash == "abc123"

    def test_pull_request_closed_ignored(self):
        payload = {
            "action": "closed",
            "pull_request": {"number": 42, "user": {"login": "gear"}, "head": {"sha": "abc"}},
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("pull_request", payload, "trigger1")
        assert result is None

    def test_issue_opened_with_command(self):
        payload = {
            "action": "opened",
            "issue": {
                "number": 10,
                "body": "report iac-ci -all",
                "user": {"login": "gear"},
            },
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("issues", payload, "trigger1")
        assert result is not None
        assert result.event_type == "issues"
        assert result.issue_number == 10
        assert result.comment_body == "report iac-ci -all"

    def test_issue_opened_no_command(self):
        payload = {
            "action": "opened",
            "issue": {
                "number": 10,
                "body": "This is a regular issue",
                "user": {"login": "gear"},
            },
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("issues", payload, "trigger1")
        assert result is None

    def test_issue_comment_on_issue(self):
        """Issue comments on issues (not PRs) should set issue_number."""
        payload = {
            "action": "created",
            "comment": {
                "body": "report iac-ci -all",
                "user": {"login": "gear"},
            },
            "issue": {"number": 10},  # no pull_request key
            "repository": {"full_name": "org/repo"},
        }
        result = parse_github_event("issue_comment", payload, "trigger1")
        assert result is not None
        assert result.pr_number is None
        assert result.issue_number == 10

    def test_unknown_event_type(self):
        result = parse_github_event("push", {}, "trigger1")
        assert result is None


# ---------------------------------------------------------------------------
# TestHandlerAPIGateway
# ---------------------------------------------------------------------------

class TestHandlerAPIGateway:
    """Handler invoked via API Gateway proxy event."""

    @patch("src.webhook.handler.boto3")
    @patch("src.webhook.handler.get_repo_settings")
    def test_successful_flow(self, mock_settings, mock_boto3):
        mock_settings.return_value = FAKE_SETTINGS
        mock_sfn = MagicMock()
        mock_boto3.client.return_value = mock_sfn

        from src.webhook.handler import handler
        event = _apigw_event(GITHUB_PAYLOAD)
        result = handler(event, None)

        assert result["statusCode"] == 200
        assert json.loads(result["body"])["message"] == "Accepted"
        mock_sfn.start_execution.assert_called_once()
        call_kwargs = mock_sfn.start_execution.call_args[1]
        sfn_input = json.loads(call_kwargs["input"])
        assert sfn_input["webhook_info"]["pr_number"] == 42
        assert sfn_input["webhook_info"]["repo_name"] == "org/repo"

    @patch("src.webhook.handler.get_repo_settings")
    def test_invalid_hmac_rejected(self, mock_settings):
        mock_settings.return_value = FAKE_SETTINGS

        from src.webhook.handler import handler
        event = _apigw_event(GITHUB_PAYLOAD)
        event["headers"]["X-Hub-Signature-256"] = "sha256=bad"
        result = handler(event, None)

        assert result["statusCode"] == 401

    @patch("src.webhook.handler.get_repo_settings")
    def test_unknown_trigger_id(self, mock_settings):
        mock_settings.side_effect = ValueError("not found")

        from src.webhook.handler import handler
        event = _apigw_event(GITHUB_PAYLOAD, trigger_id="unknown")
        result = handler(event, None)

        assert result["statusCode"] == 404

    @patch("src.webhook.handler.get_repo_settings")
    def test_missing_trigger_id(self, mock_settings):
        from src.webhook.handler import handler
        event = _apigw_event(GITHUB_PAYLOAD)
        event["pathParameters"] = {}
        result = handler(event, None)

        assert result["statusCode"] == 400
        mock_settings.assert_not_called()

    @patch("src.webhook.handler.boto3")
    @patch("src.webhook.handler.get_repo_settings")
    def test_non_actionable_event_ignored(self, mock_settings, mock_boto3):
        mock_settings.return_value = FAKE_SETTINGS

        from src.webhook.handler import handler
        payload = {"action": "edited", "comment": {"body": "LGTM!"}}
        event = _apigw_event(payload)
        result = handler(event, None)

        assert result["statusCode"] == 200
        assert json.loads(result["body"])["message"] == "Event ignored"
        mock_boto3.client.return_value.start_execution.assert_not_called()

    @patch("src.webhook.handler.boto3")
    @patch("src.webhook.handler.get_repo_settings")
    def test_base64_encoded_body(self, mock_settings, mock_boto3):
        mock_settings.return_value = FAKE_SETTINGS
        mock_sfn = MagicMock()
        mock_boto3.client.return_value = mock_sfn

        body_str = json.dumps(GITHUB_PAYLOAD)
        body_bytes = body_str.encode()
        b64_body = base64.b64encode(body_bytes).decode()

        from src.webhook.handler import handler
        event = {
            "httpMethod": "POST",
            "pathParameters": {"trigger_id": "trigger1"},
            "headers": {
                "X-GitHub-Event": "issue_comment",
                "X-Hub-Signature-256": _make_signature(body_bytes),
            },
            "body": b64_body,
            "isBase64Encoded": True,
        }
        result = handler(event, None)

        assert result["statusCode"] == 200
        assert json.loads(result["body"])["message"] == "Accepted"
        mock_sfn.start_execution.assert_called_once()


# ---------------------------------------------------------------------------
# TestHandlerSNS
# ---------------------------------------------------------------------------

class TestHandlerSNS:
    """Handler invoked via SNS trigger."""

    @patch("src.webhook.handler.boto3")
    @patch("src.webhook.handler.get_repo_settings")
    def test_successful_sns_flow(self, mock_settings, mock_boto3):
        mock_settings.return_value = FAKE_SETTINGS
        mock_sfn = MagicMock()
        mock_boto3.client.return_value = mock_sfn

        inner = {
            "trigger_id": "trigger1",
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }
        event = _sns_event(inner)

        from src.webhook.handler import handler
        result = handler(event, None)

        assert result["statusCode"] == 200
        assert json.loads(result["body"])["message"] == "Accepted"
        mock_sfn.start_execution.assert_called_once()
        sfn_input = json.loads(
            mock_sfn.start_execution.call_args[1]["input"]
        )
        assert sfn_input["webhook_info"]["pr_number"] == 42

    @patch("src.webhook.handler.boto3")
    @patch("src.webhook.handler.get_repo_settings")
    def test_sns_skips_hmac_validation(self, mock_settings, mock_boto3):
        """SNS events are trusted — no HMAC required."""
        mock_settings.return_value = FAKE_SETTINGS
        mock_sfn = MagicMock()
        mock_boto3.client.return_value = mock_sfn

        inner = {
            "trigger_id": "trigger1",
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }
        event = _sns_event(inner)

        from src.webhook.handler import handler
        result = handler(event, None)

        assert result["statusCode"] == 200

    @patch("src.webhook.handler.get_repo_settings")
    def test_sns_missing_trigger_id(self, mock_settings):
        inner = {
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }
        event = _sns_event(inner)

        from src.webhook.handler import handler
        result = handler(event, None)

        assert result["statusCode"] == 400
        mock_settings.assert_not_called()

    @patch("src.webhook.handler.boto3")
    @patch("src.webhook.handler.get_repo_settings")
    def test_sns_with_path_parameters(self, mock_settings, mock_boto3):
        """SNS payload using pathParameters style (API GW-like structure)."""
        mock_settings.return_value = FAKE_SETTINGS
        mock_sfn = MagicMock()
        mock_boto3.client.return_value = mock_sfn

        inner = {
            "pathParameters": {"trigger_id": "trigger1"},
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }
        event = _sns_event(inner)

        from src.webhook.handler import handler
        result = handler(event, None)

        assert result["statusCode"] == 200
        mock_sfn.start_execution.assert_called_once()

    @patch("src.webhook.handler.boto3")
    @patch("src.webhook.handler.get_repo_settings")
    def test_sns_pull_request_event(self, mock_settings, mock_boto3):
        mock_settings.return_value = FAKE_SETTINGS
        mock_sfn = MagicMock()
        mock_boto3.client.return_value = mock_sfn

        pr_payload = {
            "action": "opened",
            "pull_request": {
                "number": 99,
                "user": {"login": "gear"},
                "head": {"sha": "def456"},
            },
            "repository": {"full_name": "org/repo"},
        }
        inner = {
            "trigger_id": "trigger1",
            "headers": {"X-GitHub-Event": "pull_request"},
            "body": json.dumps(pr_payload),
        }
        event = _sns_event(inner)

        from src.webhook.handler import handler
        result = handler(event, None)

        assert result["statusCode"] == 200
        sfn_input = json.loads(
            mock_sfn.start_execution.call_args[1]["input"]
        )
        assert sfn_input["webhook_info"]["pr_number"] == 99
        assert sfn_input["webhook_info"]["commit_hash"] == "def456"


# ---------------------------------------------------------------------------
# TestHandlerDirect
# ---------------------------------------------------------------------------

class TestHandlerDirect:
    """Handler invoked via direct Lambda invocation."""

    @patch("src.webhook.handler.boto3")
    @patch("src.webhook.handler.get_repo_settings")
    def test_successful_direct_flow(self, mock_settings, mock_boto3):
        mock_settings.return_value = FAKE_SETTINGS
        mock_sfn = MagicMock()
        mock_boto3.client.return_value = mock_sfn

        event = {
            "trigger_id": "trigger1",
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }

        from src.webhook.handler import handler
        result = handler(event, None)

        assert result["statusCode"] == 200
        assert json.loads(result["body"])["message"] == "Accepted"
        mock_sfn.start_execution.assert_called_once()
        sfn_input = json.loads(
            mock_sfn.start_execution.call_args[1]["input"]
        )
        assert sfn_input["webhook_info"]["pr_number"] == 42
        assert sfn_input["settings"]["repo_name"] == "org/repo"

    @patch("src.webhook.handler.boto3")
    @patch("src.webhook.handler.get_repo_settings")
    def test_direct_skips_hmac_validation(self, mock_settings, mock_boto3):
        """Direct invocations are trusted — no HMAC required."""
        mock_settings.return_value = FAKE_SETTINGS
        mock_sfn = MagicMock()
        mock_boto3.client.return_value = mock_sfn

        event = {
            "trigger_id": "trigger1",
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }

        from src.webhook.handler import handler
        result = handler(event, None)

        assert result["statusCode"] == 200

    @patch("src.webhook.handler.get_repo_settings")
    def test_direct_unknown_trigger_id(self, mock_settings):
        mock_settings.side_effect = ValueError("not found")

        event = {
            "trigger_id": "unknown",
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }

        from src.webhook.handler import handler
        result = handler(event, None)

        assert result["statusCode"] == 404

    @patch("src.webhook.handler.get_repo_settings")
    def test_direct_missing_trigger_id(self, mock_settings):
        event = {
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }

        from src.webhook.handler import handler
        result = handler(event, None)

        assert result["statusCode"] == 400
        mock_settings.assert_not_called()

    @patch("src.webhook.handler.boto3")
    @patch("src.webhook.handler.get_repo_settings")
    def test_direct_non_actionable_event(self, mock_settings, mock_boto3):
        mock_settings.return_value = FAKE_SETTINGS

        event = {
            "trigger_id": "trigger1",
            "headers": {"X-GitHub-Event": "ping"},
            "body": json.dumps({}),
        }

        from src.webhook.handler import handler
        result = handler(event, None)

        assert result["statusCode"] == 200
        assert json.loads(result["body"])["message"] == "Event ignored"
        mock_boto3.client.return_value.start_execution.assert_not_called()

    @patch("src.webhook.handler.boto3")
    @patch("src.webhook.handler.get_repo_settings")
    def test_direct_with_path_parameters(self, mock_settings, mock_boto3):
        """Direct invoke using pathParameters fallback for trigger_id."""
        mock_settings.return_value = FAKE_SETTINGS
        mock_sfn = MagicMock()
        mock_boto3.client.return_value = mock_sfn

        event = {
            "pathParameters": {"trigger_id": "trigger1"},
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }

        from src.webhook.handler import handler
        result = handler(event, None)

        assert result["statusCode"] == 200
        mock_sfn.start_execution.assert_called_once()


# ---------------------------------------------------------------------------
# TestHandlerSFNPayload — verify Step Function input shape
# ---------------------------------------------------------------------------

class TestHandlerSFNPayload:
    """Verify the Step Function input payload shape is consistent across sources."""

    def _run_handler(self, event):
        with patch("src.webhook.handler.get_repo_settings") as mock_settings, \
             patch("src.webhook.handler.boto3") as mock_boto3:
            mock_settings.return_value = FAKE_SETTINGS
            mock_sfn = MagicMock()
            mock_boto3.client.return_value = mock_sfn

            from src.webhook.handler import handler
            result = handler(event, None)
            assert result["statusCode"] == 200

            sfn_input = json.loads(
                mock_sfn.start_execution.call_args[1]["input"]
            )
            return sfn_input

    def _inner_payload(self):
        return {
            "trigger_id": "trigger1",
            "headers": {"X-GitHub-Event": "issue_comment"},
            "body": json.dumps(GITHUB_PAYLOAD),
        }

    def test_sfn_payload_same_across_sources(self):
        """The SFN input should be identical regardless of event source."""
        apigw_input = self._run_handler(_apigw_event(GITHUB_PAYLOAD))
        sns_input = self._run_handler(_sns_event(self._inner_payload()))
        direct_input = self._run_handler(self._inner_payload())

        # webhook_info should be identical
        assert apigw_input["webhook_info"] == sns_input["webhook_info"]
        assert sns_input["webhook_info"] == direct_input["webhook_info"]

        # settings should be identical
        assert apigw_input["settings"] == sns_input["settings"]
        assert sns_input["settings"] == direct_input["settings"]

    def test_sfn_payload_has_required_fields(self):
        sfn_input = self._run_handler(_apigw_event(GITHUB_PAYLOAD))

        wh = sfn_input["webhook_info"]
        assert wh["event_type"] == "issue_comment"
        assert wh["action"] == "created"
        assert wh["repo_name"] == "org/repo"
        assert wh["pr_number"] == 42
        assert wh["comment_body"] == "plan iac-ci terraform/vpc"
        assert wh["username"] == "gear"
        assert wh["trigger_id"] == "trigger1"

        s = sfn_input["settings"]
        assert s["trigger_id"] == "trigger1"
        assert s["repo_name"] == "org/repo"
        assert s["git_url"] == "https://github.com/org/repo.git"
        assert s["aws_default_region"] == "us-east-1"
