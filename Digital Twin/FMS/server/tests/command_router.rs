use tokio::sync::mpsc;
use fms_sever::proto::fms_v1::{MissionCommand, CommandType};
use fms_sever::sender::CommandRouter;

fn make_cmd(cart_id: i32, mission_id: &str) -> MissionCommand {
    MissionCommand {
        mission_id: mission_id.into(),
        cart_id,
        command_type: CommandType::CmdMission as i32,
        nodes: vec![],
    }
}

#[tokio::test]
async fn test_register_and_send() {
    let router = CommandRouter::new();
    let (tx, mut rx) = mpsc::channel(32);

    router.register(1, tx).await;
    let ok = router.send_to_cart(1, make_cmd(1, "M-001")).await;

    assert!(ok);
    let received = rx.recv().await.unwrap().unwrap();
    assert_eq!(received.mission_id, "M-001");
}

#[tokio::test]
async fn test_send_to_unregistered_cart_fails() {
    let router = CommandRouter::new();
    let ok = router.send_to_cart(99, make_cmd(99, "M-999")).await;
    assert!(!ok);
}

#[tokio::test]
async fn test_unregister_removes_channel() {
    let router = CommandRouter::new();
    let (tx, _rx) = mpsc::channel(32);

    router.register(1, tx).await;
    router.unregister(1).await;

    let ok = router.send_to_cart(1, make_cmd(1, "M-001")).await;
    assert!(!ok);
}

#[tokio::test]
async fn test_connected_carts() {
    let router = CommandRouter::new();
    let (tx1, _rx1) = mpsc::channel(32);
    let (tx2, _rx2) = mpsc::channel(32);

    router.register(1, tx1).await;
    router.register(5, tx2).await;

    let mut carts = router.connected_carts().await;
    carts.sort();
    assert_eq!(carts, vec![1, 5]);
}

#[tokio::test]
async fn test_multiple_carts_independent() {
    let router = CommandRouter::new();
    let (tx1, mut rx1) = mpsc::channel(32);
    let (tx2, mut rx2) = mpsc::channel(32);

    router.register(1, tx1).await;
    router.register(2, tx2).await;

    router.send_to_cart(1, make_cmd(1, "M-A")).await;
    router.send_to_cart(2, make_cmd(2, "M-B")).await;

    assert_eq!(rx1.recv().await.unwrap().unwrap().mission_id, "M-A");
    assert_eq!(rx2.recv().await.unwrap().unwrap().mission_id, "M-B");
}
