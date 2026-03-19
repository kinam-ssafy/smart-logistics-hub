from giraffe_robot.generated import fms_pb2
from giraffe_robot.mission_state import MissionState


class MissionHandler:
    def __init__(self, mission_state: MissionState, logger):
        self._mission_state = mission_state
        self._logger        = logger

    def handle(self, cmd: fms_pb2.MissionCommand):
        # FMS 수신 미션을 MissionState에 기록 → 전역으로 공유됨
        self._mission_state.mission_id = cmd.mission_id
        self._mission_state.nodes      = list(cmd.nodes)
        self._mission_state.node_index = 0
        self._mission_state.estop      = False

        self._logger.info(f'[MissionState] 미션 수신  id={cmd.mission_id}  nodes={len(cmd.nodes)}')
        for i, node in enumerate(cmd.nodes):
            self._logger.info(f'[MissionState]   [{i}] node_id={node.node_id}  action={node.action}  ({node.target_x:.2f}, {node.target_y:.2f})')
