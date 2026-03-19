from giraffe_robot.constants import CommandType
from giraffe_robot.generated import fms_pb2
from giraffe_robot.state import RobotState
from giraffe_robot.mission_state import MissionState
from giraffe_robot.fms.command.control import ControlHandler
from giraffe_robot.fms.command.mission import MissionHandler
from giraffe_robot.fms.command.reporter import Reporter


class CommandHandler:
    def __init__(self, state: RobotState, mission_state: MissionState, logger):
        self._control = ControlHandler(mission_state, logger)
        self._mission = MissionHandler(mission_state, logger)
        self.reporter = Reporter(state, logger)   # 실행 결과를 RobotState에 기록

    def on_command(self, cmd: fms_pb2.MissionCommand):
        # FMS 수신 명령을 command_type 기준으로 라우팅
        # grpc 스레드에서 호출되므로 여기서 긴 작업 금지
        if cmd.command_type in (CommandType.CMD_ESTOP, CommandType.CMD_RESUME):
            self._control.handle(cmd)
        else:
            self._mission.handle(cmd)
