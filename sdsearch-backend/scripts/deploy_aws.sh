#!/usr/bin/env bash
set -euo pipefail
# Pass --redis enabled to use the stack's Upstash SecureString parameters.
cd "$(dirname "${BASH_SOURCE[0]}")/.."
exec "${PYTHON:-python}" -m scripts.aws_stack deploy "$@"
