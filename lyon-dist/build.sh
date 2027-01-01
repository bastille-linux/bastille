#!/bin/sh
set -eu
cd "$(dirname "$0")"
docker buildx build --platform linux/amd64 --target export --output type=local,dest=out .
