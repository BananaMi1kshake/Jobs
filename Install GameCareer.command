#!/bin/bash
if [ "$(uname -s)" != Darwin ]; then
  echo "This command requires macOS."
  exit 1
fi
cd "$(dirname "$0")" || exit 1
/bin/bash mac/run.sh install
status=$?
if [ "$status" -ne 0 ]; then echo "GameCareer could not complete this step. Review the message above."; fi
read -r -p "Press Return to close. " _
exit "$status"
