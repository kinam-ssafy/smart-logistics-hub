// build.rs : cargo build 실행 시 자동으로 먼저 실행되는 특수 파일
//
// 역할:
//   proto/fms.proto 를 읽어서 Rust 코드(.rs 파일)로 자동 변환해준다.
//   변환된 파일은 target/ 디렉토리 안에 생성되고, main.rs에서 include_proto!()로 불러온다.
//
// 흐름:
//   proto/fms.proto
//       └─(tonic_build 변환)─▶ OUT_DIR/fms.v1.rs  (자동 생성, 직접 편집 X)
//           └─(include_proto! 포함)─▶ main.rs에서 사용 가능

fn main() -> Result<(), Box<dyn std::error::Error>> {
    tonic_build::compile_protos("proto/fms.proto")?;
    //  ↑ "proto/fms.proto" 경로의 파일을 읽어서 Rust 코드로 변환
    //  ↑ ? : 에러 발생 시 즉시 반환 (Rust의 에러 전파 문법)
    Ok(())
}
