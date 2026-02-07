"""Unit tests for executor logger."""

from iac_ci.executor.logger import ExecutorLogger


class TestExecutorLogger:
    def test_default_execution_id(self):
        logger = ExecutorLogger()
        assert logger.execution_id == "executor"

    def test_custom_execution_id(self):
        logger = ExecutorLogger(execution_id="test-123")
        assert logger.execution_id == "test-123"

    def test_debug_output(self, capsys):
        logger = ExecutorLogger(execution_id="test")
        logger.debug("hello world")
        captured = capsys.readouterr()
        assert "DEBUG" in captured.out
        assert "hello world" in captured.out
        assert "test" in captured.out

    def test_info_output(self, capsys):
        logger = ExecutorLogger(execution_id="test")
        logger.info("info msg")
        captured = capsys.readouterr()
        assert "INFO" in captured.out

    def test_warn_output(self, capsys):
        logger = ExecutorLogger(execution_id="test")
        logger.warn("warning msg")
        captured = capsys.readouterr()
        assert "WARNING" in captured.out

    def test_error_output(self, capsys):
        logger = ExecutorLogger(execution_id="test")
        logger.error("error msg")
        captured = capsys.readouterr()
        assert "ERROR" in captured.err
