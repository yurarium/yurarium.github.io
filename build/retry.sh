#!/usr/bin/env bash
# Run a command, and again where it fails, after 10, 30, 90 and 180 seconds.
#
# A connection reset while downloading the store failed the build of 2026-12-15 and the site stood a
# day old for it. The pipeline has the same script; this one runs before the pipeline is fetched.
#
# RETRY_WAITS replaces the waits, for the test.
set -u
for wait in ${RETRY_WAITS:-10 30 90 180} last; do
  "$@" && exit 0
  rc=$?
  [ "$wait" = last ] && break
  echo "failed ($rc): $1; trying again in ${wait}s" >&2
  sleep "$wait"
done
exit "$rc"
