from giraffe_robot.constants import CommandType
from giraffe_robot.generated import fms_pb2
from giraffe_robot.state import RobotState


class ControlHandler:
    def __init__(self, state: RobotState, logger):
        self._state  = state
        self._logger = logger

    def handle(self, cmd: fms_pb2.MissionCommand):
        # ESTOP / RESUME 등 즉각 제어 명령 처리
        # 미션 실행과 무관하게 항상 최우선으로 처리
        if cmd.command_type == CommandType.CMD_ESTOP:
            self._logger.warn(f'[ESTOP] mission={cmd.mission_id}')
            # TODO: mission_runner.estop()
        elif cmd.command_type == CommandType.CMD_RESUME:
            self._logger.info(f'[RESUME] mission={cmd.mission_id}')
            # TODO: mission_runner.resume()
