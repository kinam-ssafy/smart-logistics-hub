import asyncio
import threading
from typing import Callable

from giraffe_robot.generated import fms_pb2
from giraffe_robot.fms.grpc.config import GrpcConfig
from giraffe_robot.fms.grpc.stream import GrpcStream


class GrpcConnection:
    def __init__(self, cfg: GrpcConfig, on_mission_command: Callable[[fms_pb2.MissionCommand], None], logger=None):
        self._cfg    = cfg
        self._logger = logger
        self._stream = GrpcStream(on_mission_command)  # 실제 송수신 담당

        # asyncio 이벤트 루프를 별도 스레드에서 실행 (ROS2 spin과 분리)
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._start, daemon=True).start()

    def send(self, status: fms_pb2.CartStatus):
        # ROS2 타이머(메인 스레드)에서 호출 → 스레드 안전하게 asyncio 큐에 전달
        self._stream.enqueue(self._loop, status)

    def _start(self):
        # 백그라운드 스레드 진입점: 이벤트 루프를 이 스레드에 등록 후 재연결 루프 실행
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._retry_loop())

    async def _retry_loop(self):
        # 연결 실패 또는 끊김 시 지수 백오프(최대 30초)로 재연결 반복
        backoff = 1.0
        while True:
            try:
                await self._stream.run(self._cfg, self._logger)
                backoff = 1.0
            except Exception as e:
                if self._logger:
                    self._logger.error(f'[GrpcConnection] {e} → {backoff:.0f}초 후 재연결')
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30.0)
