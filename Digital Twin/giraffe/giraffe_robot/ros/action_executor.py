"""
ActionExecutor
==============
Navigator가 waypoint 도착 후 호출하는 작업 실행기.

ActionType에 따라 적절한 ROS2 서비스를 순차 호출한다:
  PICKUP  → tote_align → task_pickup
  DROPOFF → task_dropoff
  RESTOCK → tote_align → task_restock
  CHARGE / HUMAN_ASSIST → 타이머 대기
"""

import time
from threading import Thread

import rclpy
from std_srvs.srv import Trigger

from giraffe_robot.constants import ActionType, ActionResult


class ActionExecutor:

    # CHARGE / HUMAN_ASSIST 대기 시간
    WAIT_DURATION = 5.0

    def __init__(self, node, reporter, callback_group):
        self._node = node
        self._reporter = reporter
        self._logger = node.get_logger()

        ns = node.get_namespace().rstrip('/')

        self._align_client = node.create_client(
            Trigger, f'{ns}/tote_align', callback_group=callback_group)
        self._pickup_client = node.create_client(
            Trigger, f'{ns}/task_pickup', callback_group=callback_group)
        self._dropoff_client = node.create_client(
            Trigger, f'{ns}/task_dropoff', callback_group=callback_group)
        self._restock_client = node.create_client(
            Trigger, f'{ns}/task_restock', callback_group=callback_group)

        self._logger.info('[ActionExecutor] 초기화 완료')

    # ------------------------------------------------------------------
    #  공개 API
    # ------------------------------------------------------------------

    def execute(self, mission_node, done_callback):
        """비동기 작업 실행. 완료 시 done_callback(ActionResult) 호출."""
        thread = Thread(
            target=self._run,
            args=(mission_node, done_callback),
            daemon=True,
        )
        thread.start()

    # ------------------------------------------------------------------
    #  내부 실행 (별도 스레드)
    # ------------------------------------------------------------------

    def _run(self, mission_node, done_callback):
        action = mission_node.action
        node_id = mission_node.node_id

        self._logger.info(f'[ActionExecutor] 작업 시작 node={node_id} action={action}')

        if action == ActionType.PICKUP:
            result = self._do_pickup(node_id)
        elif action == ActionType.DROPOFF:
            result = self._do_dropoff(node_id)
        elif action == ActionType.RESTOCK:
            result = self._do_restock(node_id)
        else:
            # CHARGE, HUMAN_ASSIST 등
            self._logger.info(f'[ActionExecutor] 대기 작업 ({self.WAIT_DURATION}s)')
            time.sleep(self.WAIT_DURATION)
            result = ActionResult.SUCCESS

        self._logger.info(f'[ActionExecutor] 작업 완료 node={node_id} result={result}')
        done_callback(result)

    # ------------------------------------------------------------------
    #  작업별 서비스 시퀀스
    # ------------------------------------------------------------------

    def _do_pickup(self, node_id):
        # 1. 토트 미세정렬 (실패해도 pick 시도 — non-fatal)
        ok, msg = self._call_service(self._align_client, 'tote_align', timeout=30.0)
        if not ok:
            self._logger.warn(
                f'[ActionExecutor] 정렬 실패 (non-fatal, pick 시도 계속): {msg}')

        # 2. 슬라이드+그립 (Unity) — 시퀀서 내부 타임아웃 120초에 맞춤
        ok, msg = self._call_service(self._pickup_client, 'task_pickup', timeout=150.0)
        if not ok:
            self._logger.warn(f'[ActionExecutor] 픽업 실패: {msg}')
            return ActionResult.PICKUP_FAILED

        return ActionResult.SUCCESS

    def _do_dropoff(self, node_id):
        ok, msg = self._call_service(self._dropoff_client, 'task_dropoff', timeout=30.0)
        if not ok:
            self._logger.warn(f'[ActionExecutor] 드롭오프 실패: {msg}')
            return ActionResult.FAILED_GENERIC
        return ActionResult.SUCCESS

    def _do_restock(self, node_id):
        # 1. 토트 미세정렬
        ok, msg = self._call_service(self._align_client, 'tote_align', timeout=30.0)
        if not ok:
            self._logger.warn(f'[ActionExecutor] 정렬 실패: {msg}')
            return ActionResult.FAILED_GENERIC

        # 2. 슬라이드+릴리즈 (Unity)
        ok, msg = self._call_service(self._restock_client, 'task_restock', timeout=60.0)
        if not ok:
            self._logger.warn(f'[ActionExecutor] 재입고 실패: {msg}')
            return ActionResult.FAILED_GENERIC

        return ActionResult.SUCCESS

    # ------------------------------------------------------------------
    #  서비스 호출 헬퍼
    # ------------------------------------------------------------------

    def _call_service(self, client, name, timeout=15.0):
        """서비스 호출. (success, message) 튜플 반환.

        NOTE: rclpy.spin_until_future_complete를 daemon thread에서 호출하면
        메인 executor와 충돌하여 데드락 발생. polling 방식으로 대체.
        """
        if not client.wait_for_service(timeout_sec=5.0):
            return False, f'{name} service not available'

        self._logger.info(f'[ActionExecutor] → {name} 호출')
        future = client.call_async(Trigger.Request())

        # polling 방식: daemon thread에서 안전하게 future 완료 대기
        t0 = time.time()
        while not future.done():
            if time.time() - t0 > timeout:
                future.cancel()
                return False, f'{name} timeout ({timeout}s)'
            time.sleep(0.1)

        if future.result() is None:
            return False, f'{name} returned None'

        resp = future.result()
        self._logger.info(f'[ActionExecutor] ← {name}: success={resp.success} msg={resp.message}')
        return resp.success, resp.message
