"""Unit tests for the input resolver."""

import base64
import json
import os
import pytest
import zipfile
from io import BytesIO
from unittest.mock import MagicMock, patch

from iac_ci.executor.buildspec import BuildSpec, EnvSpec
from iac_ci.executor.input_resolver import InputResolver
from iac_ci.executor.logger import ExecutorLogger


@pytest.fixture
def resolver():
    return InputResolver(logger=ExecutorLogger(execution_id="test"))


class TestResolveVariables:
    def test_sets_env_vars(self, resolver, monkeypatch):
        env = {}
        env_spec = EnvSpec(variables={"FOO": "bar", "BAZ": "qux"})
        resolver.resolve_variables(env_spec, env)
        assert env["FOO"] == "bar"
        assert env["BAZ"] == "qux"
        assert os.environ["FOO"] == "bar"

    def test_empty_variables(self, resolver):
        env = {}
        env_spec = EnvSpec()
        resolver.resolve_variables(env_spec, env)
        assert env == {}


class TestResolveSSMParams:
    def test_fetches_and_sets(self, resolver):
        mock_session = MagicMock()
        mock_ssm = MagicMock()
        mock_ssm.get_parameter.return_value = {
            "Parameter": {"Value": "secret123"}
        }
        mock_session.client.return_value = mock_ssm
        resolver._session = mock_session

        env = {}
        env_spec = EnvSpec(parameter_store={"MY_SECRET": "/path/to/param"})
        resolver.resolve_ssm_params(env_spec, env)

        mock_ssm.get_parameter.assert_called_once_with(
            Name="/path/to/param", WithDecryption=True
        )
        assert env["MY_SECRET"] == "secret123"

    def test_handles_ssm_error(self, resolver):
        mock_session = MagicMock()
        mock_ssm = MagicMock()
        mock_ssm.get_parameter.side_effect = Exception("SSM error")
        mock_session.client.return_value = mock_ssm
        resolver._session = mock_session

        env = {}
        env_spec = EnvSpec(parameter_store={"MY_SECRET": "/bad/path"})
        resolver.resolve_ssm_params(env_spec, env)
        assert "MY_SECRET" not in env

    def test_skips_when_empty(self, resolver):
        env = {}
        env_spec = EnvSpec()
        resolver.resolve_ssm_params(env_spec, env)
        assert env == {}


class TestResolveSecrets:
    def test_fetches_and_sets(self, resolver):
        mock_session = MagicMock()
        mock_sm = MagicMock()
        mock_sm.get_secret_value.return_value = {"SecretString": "s3cret"}
        mock_session.client.return_value = mock_sm
        resolver._session = mock_session

        env = {}
        env_spec = EnvSpec(secrets_manager={"DB_PASS": "arn:aws:sm:secret"})
        resolver.resolve_secrets(env_spec, env)

        mock_sm.get_secret_value.assert_called_once_with(
            SecretId="arn:aws:sm:secret"
        )
        assert env["DB_PASS"] == "s3cret"

    def test_handles_secrets_error(self, resolver):
        mock_session = MagicMock()
        mock_sm = MagicMock()
        mock_sm.get_secret_value.side_effect = Exception("not found")
        mock_session.client.return_value = mock_sm
        resolver._session = mock_session

        env = {}
        env_spec = EnvSpec(secrets_manager={"DB_PASS": "bad-arn"})
        resolver.resolve_secrets(env_spec, env)
        assert "DB_PASS" not in env


class TestResolveS3Source:
    def test_downloads_and_extracts(self, resolver, tmp_path):
        # Create a test zip in memory
        zip_buf = BytesIO()
        with zipfile.ZipFile(zip_buf, "w") as zf:
            zf.writestr("main.tf", 'resource "null_resource" "test" {}')
        zip_buf.seek(0)

        mock_session = MagicMock()
        mock_s3 = MagicMock()
        mock_s3.download_fileobj.side_effect = (
            lambda bucket, key, buf: buf.write(zip_buf.read())
        )
        mock_session.client.return_value = mock_s3
        resolver._session = mock_session

        extract_dir = str(tmp_path / "extracted")
        env = {}
        env_spec = EnvSpec(
            s3={"bucket": "test-bucket", "key": "src.zip", "extract_to": extract_dir}
        )
        resolver.resolve_s3_source(env_spec, env)

        assert os.path.exists(os.path.join(extract_dir, "main.tf"))

    def test_skips_when_no_s3(self, resolver):
        env = {}
        env_spec = EnvSpec()
        resolver.resolve_s3_source(env_spec, env)
        # no error, no changes

    def test_skips_when_bucket_missing(self, resolver):
        env = {}
        env_spec = EnvSpec(s3={"key": "src.zip", "extract_to": "/tmp/ws"})
        resolver.resolve_s3_source(env_spec, env)
        # no error

    def test_handles_download_error(self, resolver):
        mock_session = MagicMock()
        mock_s3 = MagicMock()
        mock_s3.download_fileobj.side_effect = Exception("network error")
        mock_session.client.return_value = mock_s3
        resolver._session = mock_session

        env = {}
        env_spec = EnvSpec(
            s3={"bucket": "b", "key": "k", "extract_to": "/tmp/ws"}
        )
        resolver.resolve_s3_source(env_spec, env)
        # no crash


class TestResolveEnvFiles:
    def test_loads_enc_file(self, resolver, tmp_path):
        content = "KEY1=val1\nKEY2=val2"
        encoded = base64.b64encode(content.encode())
        enc_file = tmp_path / "build_env_vars.env.enc"
        enc_file.write_bytes(encoded)

        env = {}
        resolver.resolve_env_files(str(tmp_path), env)
        assert env["KEY1"] == "val1"
        assert env["KEY2"] == "val2"

    def test_skips_missing_files(self, resolver, tmp_path):
        env = {}
        resolver.resolve_env_files(str(tmp_path), env)
        assert env == {}

    def test_handles_bad_encoding(self, resolver, tmp_path):
        enc_file = tmp_path / "build_env_vars.env.enc"
        enc_file.write_bytes(b"not valid base64!!!")

        env = {}
        resolver.resolve_env_files(str(tmp_path), env)
        # should not crash


class TestResolveAll:
    def test_resolve_all_calls_each(self, resolver):
        """Verify resolve_all invokes all sub-resolvers."""
        spec = BuildSpec.from_dict(
            {
                "env": {"variables": {"X": "1"}},
                "phases": {"build": {"commands": ["echo ok"]}},
            }
        )
        env = {}
        resolver.resolve_all(spec, env)
        assert env["X"] == "1"
