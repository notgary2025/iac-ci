import subprocess
import tarfile
from pathlib import Path

from src.domain.cmd_builder.installers import render_installer


def _archive(tmp_path: Path) -> Path:
    binary = tmp_path / "tofu"
    binary.write_text("#!/usr/bin/env bash\n")
    binary.chmod(0o755)
    archive = tmp_path / "tofu.tar.gz"
    with tarfile.open(archive, "w:gz") as contents:
        contents.add(binary, arcname="tofu")
    return archive


def _curl(tmp_path: Path, archive: Path, cache_exit: int) -> None:
    curl = tmp_path / "curl"
    curl.write_text(f'''#!/usr/bin/env bash
is_cache=false
[[ "$*" == *"cache"* ]] && is_cache=true
while [ "$#" -gt 0 ]; do
  if [ "$1" = "-o" ]; then
    if $is_cache && [ {cache_exit} -ne 0 ]; then exit {cache_exit}; fi
    cp "{archive}" "$2"; exit 0
  fi
  shift
done
''')
    curl.chmod(0o755)


def test_installer_version_selects_a_versioned_archive():
    old_version = render_installer("tofu", "1.8.0", "lambda", "0" * 64)
    new_version = render_installer("tofu", "1.9.0", "lambda", "0" * 64)

    assert 'archive="$BIN_DIR/tofu-1.8.0.download"' in old_version
    assert 'archive="$BIN_DIR/tofu-1.9.0.download"' in new_version
    assert old_version != new_version


def test_installer_executes_cache_hit_path(tmp_path, monkeypatch):
    archive = _archive(tmp_path)
    _curl(tmp_path, archive, 0)
    monkeypatch.setenv("PATH", f"{tmp_path}:{__import__('os').environ['PATH']}")
    monkeypatch.setenv("CACHE_GET_URL_TOFU", "https://cache/tofu")
    monkeypatch.setenv("CACHE_PUT_URL_TOFU", "https://cache/tofu")
    monkeypatch.setenv("UPSTREAM_URL_TOFU", "https://upstream/tofu")
    subprocess.run(["bash", "-c", "set -e\n" + render_installer("tofu", "1.8.0", "lambda", "0" * 64)], check=True)
    assert Path("/tmp/lambda/bin/tofu").exists()


def test_installer_fails_on_real_sha256_mismatch(tmp_path, monkeypatch):
    archive = _archive(tmp_path)
    _curl(tmp_path, archive, 22)
    monkeypatch.setenv("PATH", f"{tmp_path}:{__import__('os').environ['PATH']}")
    monkeypatch.setenv("CACHE_GET_URL_TOFU", "https://cache/tofu")
    monkeypatch.setenv("CACHE_PUT_URL_TOFU", "https://cache/tofu")
    monkeypatch.setenv("UPSTREAM_URL_TOFU", "https://upstream/tofu")
    completed = subprocess.run(["bash", "-c", "set -e\n" + render_installer("tofu", "1.8.0", "lambda", "0" * 64)], text=True, capture_output=True)
    assert completed.returncode != 0
    assert "FAILED" in completed.stdout
