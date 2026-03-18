#!/usr/bin/env bash
# proto 코드 생성 스크립트
# 실행: bash scripts/generate_proto.sh

set -e

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROTO_FILE="$REPO_ROOT/fms.proto"
OUT_DIR="$REPO_ROOT/giraffe_robot/generated"

mkdir -p "$OUT_DIR"

python3 -m grpc_tools.protoc \
    --proto_path="$REPO_ROOT" \
    --proto_path="$(python3 -c 'import grpc_tools, os; print(os.path.dirname(grpc_tools.__file__))')" \
    --python_out="$OUT_DIR" \
    --grpc_python_out="$OUT_DIR" \
    "$PROTO_FILE"

# 생성된 import 경로를 패키지 내부 경로로 수정
sed -i 's/^import fms_pb2/from giraffe_robot.generated import fms_pb2/' \
    "$OUT_DIR/fms_pb2_grpc.py"

echo "생성 완료: $OUT_DIR"
ls "$OUT_DIR"
