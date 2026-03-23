import os
from dataclasses import dataclass


@dataclass
class GrpcConfig:
    address:  str   # "host:port"  예) "ec2-xxx.compute.amazonaws.com:50051"
    auth_key: str   # FMS 서버와 공유하는 사전 공유 키 (pre-shared key)

    @staticmethod
    def from_env() -> 'GrpcConfig':
        # 환경변수에서 읽기 (코드에 키를 직접 박지 않음)
        # 미설정 시 기본값은 로컬 개발용
        address  = os.environ.get('FMS_ADDRESS',  'localhost:50051').strip()
        auth_key = os.environ.get('FMS_AUTH_KEY', '').strip()

        if not auth_key:
            raise RuntimeError('FMS_AUTH_KEY 환경변수가 설정되지 않았습니다.')

        return GrpcConfig(address=address, auth_key=auth_key)

    @property
    def metadata(self) -> list[tuple[str, str]]:
        # gRPC 요청 시 헤더처럼 전송될 인증 메타데이터
        return [('x-auth-key', self.auth_key)]
