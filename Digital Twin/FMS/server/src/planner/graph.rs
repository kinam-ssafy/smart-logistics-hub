use serde::Deserialize;

/// 로봇 이동 속도 (m/s) — 엣지 cost 계산용
const ROBOT_SPEED: f64 = 0.8;

/// ros_graph.json을 바이너리에 임베드
const GRAPH_JSON: &str = include_str!("../../data/ros_graph.json");

// ── JSON 역직렬화 ──

#[derive(Deserialize)]
struct RawGraph {
    nodes: Vec<RawNode>,
    edges: Vec<RawEdge>,
}

#[derive(Deserialize)]
#[allow(dead_code)]
struct RawNode {
    id: usize,
    x: f64,
    y: f64,
    #[serde(rename = "type")]
    node_type: String,
    #[serde(default)]
    zone_id: Option<i32>,
}

#[derive(Deserialize)]
struct RawEdge {
    from: usize,
    to: usize,
}

// ── 공개 구조체 ──

/// 그래프 노드
#[derive(Debug, Clone, Copy)]
pub struct GraphNode {
    pub id: usize,
    pub x: f64,
    pub y: f64,
}

/// 인접 리스트의 엣지 하나
#[derive(Debug, Clone, Copy)]
pub struct Edge {
    pub to: usize,     // 목적지 노드 인덱스
    pub cost: u32,     // 이동 시간 (초, 올림)
}

/// 웨이포인트 그래프 (ros_graph.json 기반)
/// - nodes[i].id == i 보장 (JSON의 id 순서대로)
/// - adjacency: 노드별 양방향 엣지 목록
#[derive(Debug)]
pub struct WaypointGraph {
    pub nodes: Vec<GraphNode>,
    pub adjacency: Vec<Vec<Edge>>,
}

impl WaypointGraph {
    /// ros_graph.json에서 그래프 구축
    pub fn build() -> Self {
        let raw: RawGraph =
            serde_json::from_str(GRAPH_JSON).expect("ros_graph.json 파싱 실패");

        // ── 노드 배열 구축 (id 순서대로) ──
        let n = raw.nodes.len();
        let mut nodes = vec![GraphNode { id: 0, x: 0.0, y: 0.0 }; n];
        for rn in &raw.nodes {
            assert!(rn.id < n, "노드 id가 범위를 벗어남: {}", rn.id);
            nodes[rn.id] = GraphNode {
                id: rn.id,
                x: rn.x,
                y: rn.y,
            };
        }

        // ── 인접 리스트 구축 (양방향) ──
        let mut adjacency: Vec<Vec<Edge>> = vec![Vec::new(); n];

        for re in &raw.edges {
            let dist = distance(&nodes[re.from], &nodes[re.to]);
            let cost = (dist / ROBOT_SPEED).ceil().max(1.0) as u32;
            adjacency[re.from].push(Edge { to: re.to, cost });
            adjacency[re.to].push(Edge { to: re.from, cost });
        }

        eprintln!(
            "[graph] 그래프 구축 완료: nodes={}, edges={}",
            n,
            raw.edges.len(),
        );

        Self { nodes, adjacency }
    }

    /// 좌표 (x, y)에서 가장 가까운 노드 인덱스
    pub fn nearest_node(&self, x: f64, y: f64) -> usize {
        self.nodes
            .iter()
            .enumerate()
            .min_by(|(_, a), (_, b)| {
                let da = (a.x - x).powi(2) + (a.y - y).powi(2);
                let db = (b.x - x).powi(2) + (b.y - y).powi(2);
                da.partial_cmp(&db).unwrap()
            })
            .map(|(i, _)| i)
            .unwrap()
    }

    /// 두 노드 간 유클리드 거리 기반 휴리스틱 (초 단위)
    pub fn heuristic(&self, a: usize, b: usize) -> u32 {
        let dist = distance(&self.nodes[a], &self.nodes[b]);
        (dist / ROBOT_SPEED).ceil().max(1.0) as u32
    }
}

/// 유클리드 거리
fn distance(a: &GraphNode, b: &GraphNode) -> f64 {
    ((a.x - b.x).powi(2) + (a.y - b.y).powi(2)).sqrt()
}
