from giraffe_robot.generated import fms_pb2
from giraffe_robot.state import RobotState


class MissionHandler:
    def __init__(self, state: RobotState, logger):
        self._state  = state
        self._logger = logger

    def handle(self, cmd: fms_pb2.MissionCommand):
        # CMD_MISSION: FMS 신규 지시 또는 로봇 보고 후 FMS 재지시 모두 유입
        # nodes 배열을 mission_runner에 넘겨 순서대로 실행
        self._logger.info(f'[MISSION] id={cmd.mission_id}  nodes={len(cmd.nodes)}')
        # TODO: mission_runner.execute(cmd)
