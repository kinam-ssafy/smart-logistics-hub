from dataclasses import dataclass, field

from giraffe_robot.generated import fms_pb2


@dataclass
class MissionState:
    # FMS로부터 수신한 현재 미션
    mission_id: str                       = ''
    nodes:      list                      = field(default_factory=list)  # list[fms_pb2.MissionNode]
    node_index: int                       = 0     # 현재 실행 중인 노드 번호

    # 제어 플래그
    estop:      bool                      = False  # 긴급정지 여부

    def current_node(self) -> fms_pb2.MissionNode | None:
        # 현재 실행해야 할 노드 반환. 없으면 None.
        if self.node_index < len(self.nodes):
            return self.nodes[self.node_index]
        return None

    def is_complete(self) -> bool:
        # 모든 노드를 소화했는지 여부
        return self.node_index >= len(self.nodes)
