import asyncio
from typing import Callable

import grpc

from giraffe_robot.generated import fms_pb2, fms_pb2_grpc
from giraffe_robot.fms.grpc.config import GrpcConfig


class GrpcStream:
    def __init__(self, on_mission_command: Callable[[fms_pb2.MissionCommand], None]):
        self._on_mission_command = on_mission_command  # MissionCommand 수신 시 호출할 콜백
        self._queue: asyncio.Queue | None = None       # CartStatus 송신 큐 (asyncio 루프 안에서만 사용)

    def enqueue(self, loop: asyncio.AbstractEventLoop, status: fms_pb2.CartStatus):
        # 메인(ROS2) 스레드 → asyncio 스레드로 스레드 안전하게 CartStatus 전달
        if self._queue is not None:
            loop.call_soon_threadsafe(self._queue.put_nowait, status)

    async def run(self, cfg: GrpcConfig, logger=None):
        # FMS에 채널 연결 후 ControlStream 양방향 스트림 시작
        # 연결이 끊기거나 예외 발생 시 호출자(connection.py)로 예외를 올림
        self._queue = asyncio.Queue()

        async with grpc.aio.insecure_channel(cfg.address) as channel:
            stub = fms_pb2_grpc.FleetManagementStub(channel)
            if logger:
                logger.info(f'[GrpcStream] ControlStream 연결됨: {cfg.address}')

            # metadata에 auth_key 삽입 → FMS 서버가 키 검증 후 통신 허용
            async for mission_cmd in stub.ControlStream(self._generate(), metadata=cfg.metadata):
                self._on_mission_command(mission_cmd)

    async def _generate(self):
        # 송신 큐에서 CartStatus를 꺼내 gRPC 스트림으로 흘려보내는 제너레이터
        while True:
            status = await self._queue.get()
            # print(f'[DEBUG] CartStatus 전송 cart_id={status.cart_id} x={status.x} y={status.y}', flush=True)
            yield status
