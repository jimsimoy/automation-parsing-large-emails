#!/bin/bash

set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "Usage: ./git-commit.sh \"commit message\""
  exit 1
fi

message="$1"

git add .
git commit -m "${message}"
./git-push-current.sh
