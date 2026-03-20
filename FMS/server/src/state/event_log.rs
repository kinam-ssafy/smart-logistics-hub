use std::time::SystemTime;
use crate::proto::fms_v1::{CartState, CartStatus, ActionResult, ActionType};

/// 이벤트 종류 (cart_status_log.event_type과 1:1 매핑)
#[derive(Debug, Clone, PartialEq)]
pub enum EventType {
    StateChange,
    NodeArrived,
    ActionResult,
    MissionComplete,
    MissionAbort,
}

impl EventType {
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::StateChange     => "STATE_CHANGE",
            Self::NodeArrived     => "NODE_ARRIVED",
            Self::ActionResult    => "ACTION_RESULT",
            Self::MissionComplete => "MISSION_COMPLETE",
            Self::MissionAbort    => "MISSION_ABORT",
        }
    }
}

/// proto CartState int → DB VARCHAR
pub fn cart_state_to_str(state: i32) -> &'static str {
    match state {
        s if s == CartState::Idle as i32     => "CART_STATE_IDLE",
        s if s == CartState::Moving as i32   => "CART_STATE_MOVING",
        s if s == CartState::Avoiding as i32 => "CART_STATE_AVOIDING",
        s if s == CartState::Working as i32  => "CART_STATE_WORKING",
        s if s == CartState::Charging as i32 => "CART_STATE_CHARGING",
        s if s == CartState::Error as i32    => "CART_STATE_ERROR",
        _                                    => "CART_STATE_IDLE",
    }
}

/// proto ActionResult int → DB VARCHAR
pub fn action_result_to_str(result: i32) -> &'static str {
    match result {
        r if r == ActionResult::ResultSuccess as i32       => "RESULT_SUCCESS",
        r if r == ActionResult::ResultFailedGeneric as i32 => "RESULT_FAILED_GENERIC",
        r if r == ActionResult::ResultPickupFailed as i32  => "RESULT_PICKUP_FAILED",
        r if r == ActionResult::ResultPathBlocked as i32   => "RESULT_PATH_BLOCKED",
        _                                                  => "RESULT_UNKNOWN",
    }
}

/// proto ActionType int → DB VARCHAR
pub fn action_type_to_str(action: i32) -> &'static str {
    match action {
        a if a == ActionType::ActionPickup as i32      => "ACTION_PICKUP",
        a if a == ActionType::ActionDropoff as i32     => "ACTION_DROPOFF",
        a if a == ActionType::ActionCharge as i32      => "ACTION_CHARGE",
        a if a == ActionType::ActionHumanAssist as i32 => "ACTION_HUMAN_ASSIST",
        a if a == ActionType::ActionRestock as i32     => "ACTION_RESTOCK",
        _                                              => "ACTION_NONE",
    }
}

/// 메모리에 버퍼링되는 이벤트 로그 엔트리.
/// 세션 종료(서버 shutdown) 시 cart_status_log에 bulk INSERT.
#[derive(Debug, Clone)]
pub struct CartEventLog {
    pub cart_id: i32,
    pub event_type: EventType,
    pub x: f32,
    pub y: f32,
    pub state: String,
    pub battery_level: f32,
    pub current_mission_id: String,
    pub last_node_id: String,
    pub last_action_result: String,
    pub recorded_at: SystemTime,
}

impl CartEventLog {
    /// CartStatus + EventType → CartEventLog 생성
    /// last_action_result는 ActionResult 이벤트일 때만 채워지고, 나머지는 빈 문자열.
    pub fn from_status(status: &CartStatus, event_type: EventType) -> Self {
        let last_action_result = match event_type {
            EventType::ActionResult | EventType::MissionComplete => {
                action_result_to_str(status.last_action_result).to_string()
            }
            _ => String::new(),
        };

        Self {
            cart_id: status.cart_id,
            event_type,
            x: status.x,
            y: status.y,
            state: cart_state_to_str(status.state).to_string(),
            battery_level: status.battery_level,
            current_mission_id: status.current_mission_id.clone(),
            last_node_id: status.last_processed_node_id.clone(),
            last_action_result,
            recorded_at: SystemTime::now(),
        }
    }
}
