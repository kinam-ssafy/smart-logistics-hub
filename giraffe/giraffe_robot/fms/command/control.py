from giraffe_robot.constants import CommandType
from giraffe_robot.generated import fms_pb2
from giraffe_robot.mission_state import MissionState


class ControlHandler:
    def __init__(self, mission_state: MissionState, logger):
        self._mission_state = mission_state
        self._logger        = logger

    def handle(self, cmd: fms_pb2.MissionCommand):
        # ESTOP / RESUME 플래그를 MissionState에 기록 → 전역으로 공유됨
        if cmd.command_type == CommandType.CMD_ESTOP:
            self._mission_state.estop = True
            self._logger.warn(f'[MissionState] ESTOP  mission={cmd.mission_id}  estop=True')
        elif cmd.command_type == CommandType.CMD_RESUME:
            self._mission_state.estop = False
            self._logger.info(f'[MissionState] RESUME  mission={cmd.mission_id}  estop=False')
