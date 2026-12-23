#!/usr/bin/env bash
set -euo pipefail

# Generate SwiftProtobuf and gRPC-Swift 1.x stubs from proto/mission_control.proto
# Supports optional GRPC_SWIFT_PLUGIN env var to pin protoc-gen-grpc-swift 1.24.2.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROTO_DIR="${ROOT_DIR}/proto"
OUT_DIR="${ROOT_DIR}/ios-app/MissionControlApp/Core/Generated"

mkdir -p "${OUT_DIR}"

GRPC_PLUGIN_ARG=()
if [[ -n "${GRPC_SWIFT_PLUGIN:-}" ]]; then
  GRPC_PLUGIN_ARG=(--plugin="protoc-gen-grpc-swift=${GRPC_SWIFT_PLUGIN}")
fi

protoc \
  -I "${PROTO_DIR}" \
  "${GRPC_PLUGIN_ARG[@]}" \
  --swift_out="${OUT_DIR}" \
  --swift_opt=Visibility=Public \
  --grpc-swift_out="${OUT_DIR}" \
  --grpc-swift_opt=Visibility=Public,Client=true,Server=false \
  "${PROTO_DIR}/mission_control.proto"

echo "Generated Swift gRPC stubs in ${OUT_DIR}"
