#!/bin/bash
# Run tools/check_forbidden_calls.py; the rules are in its RULES
#
# Usage from Git Bash: ./tools/forbidden_calls_check.sh

python tools/check_forbidden_calls.py "$@"
