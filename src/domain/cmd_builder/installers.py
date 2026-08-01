"""Shell fragments for deterministic binary installation."""


PINNED_SHA256 = {
    ("tfsec", "1.28.10"): "16601d830bf13590cf2e9537e48d1a9c33f87b2f715f46e359f93fc4457320bc",
    ("infracost", "0.10.39"): "4c23dc9de85bd16832a3ab9b2f5b48d24255af3df410ad8aab2609f4b2c47fc6",
    ("terraform", "1.8.5"): "bb1ee3e8314da76658002e2e584f2d8854b6def50b7f124e27b957a42ddacfea",
    ("tofu", "1.8.0"): "cb54a998eae5dc5890a8d1adacf9b6fe396a57fc6257a9154ccdebb3035b63b8",
}

def bin_dir(target: str) -> str:
    if target == "lambda":
        return "/tmp/lambda/bin"
    if target == "codebuild":
        return "/usr/local/bin"
    raise ValueError(f"unknown execution target: {target}")


def _environment_name(binary: str, prefix: str) -> str:
    return f"{prefix}_{binary.upper().replace('-', '_')}"


def render_installer(binary: str, version: str, target: str, checksum: str) -> str:
    """Use a per-binary archive cache, with checksum-verified upstream fallback."""
    directory = bin_dir(target)
    cache_get = _environment_name(binary, "CACHE_GET_URL")
    cache_put = _environment_name(binary, "CACHE_PUT_URL")
    upstream = _environment_name(binary, "UPSTREAM_URL")
    extract = "python3 -c 'import zipfile, sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' \"$archive\" \"$extract_dir\"" if binary == "terraform" else "python3 -c 'import tarfile, sys; tarfile.open(sys.argv[1]).extractall(sys.argv[2], filter=\"data\")' \"$archive\" \"$extract_dir\""
    return f'''BIN_DIR={directory!r}
mkdir -p "$BIN_DIR"
archive="$BIN_DIR/{binary}-{version}.download"
extract_dir="$(mktemp -d)"
if ! curl --fail-with-body --show-error "${{{cache_get}}}" -o "$archive"; then
  test -n "${{{upstream}:?}}"
  curl --fail-with-body --show-error "${{{upstream}}}" -o "$archive"
  echo "{checksum}  $archive" | sha256sum -c -
  curl --fail-with-body --show-error --upload-file "$archive" "${{{cache_put}}}"
fi
{extract}
installed="$extract_dir/{binary}"
if [ ! -f "$installed" ]; then installed="$extract_dir/{binary}-linux-amd64"; fi
test -f "$installed"
mv "$installed" "$BIN_DIR/{binary}"
rm -rf "$extract_dir"
chmod +x "$BIN_DIR/{binary}"
'''
