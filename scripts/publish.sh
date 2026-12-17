#!/usr/bin/env bash
# Publish the committed state of this repo to the Hugging Face Space (the Reachy Mini app store).
# Needs `hf auth login` (write token) once. Uploads only git-tracked files, via the Hub API, so binary
# assets (fonts) don't trip the Space's git binary-file rule and no local git remote/upstream changes.
#   scripts/publish.sh            # Space = <your HF user>/reachy_radio
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -n "$(git status --porcelain)" ]; then
  echo "Uncommitted changes; commit first so the Space matches a git commit." >&2
  exit 1
fi

git ls-files > "${TMPDIR:-/tmp}/reachy_radio_files.txt"
uvx --with huggingface_hub python - "$(git rev-parse --short HEAD)" <<'EOF'
import os, sys
from huggingface_hub import HfApi

api = HfApi()
repo = f"{api.whoami()['name']}/reachy_radio"
api.create_repo(repo, repo_type="space", space_sdk="static", private=False, exist_ok=True)
files = open(os.path.join(os.environ.get("TMPDIR", "/tmp"), "reachy_radio_files.txt")).read().split()
info = api.upload_folder(folder_path=".", repo_id=repo, repo_type="space", allow_patterns=files,
                         commit_message=f"Reachy Radio (github.com/jmanhart/reachy_radio {sys.argv[1]})")
print("published:", info.commit_url)
EOF
