#!/bin/sh
# Starts the demo in its container: waits for its own FHIR server (which
# shares this container's network, so it is on 127.0.0.1), loads the made-up
# clinic into it (each resource is written by id, so loading again changes
# nothing), then serves. Settings come from the environment; see the README's
# "Live demo" section.
set -eu
for _ in $(seq 1 120); do
    curl -sf "$FHIR_URL/metadata" >/dev/null && break
    sleep 2
done
record-access-audit load-made-up
exec record-access-audit serve
