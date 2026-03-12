# FMS Web — 물류센터 관제 UI

단일 태블릿 뷰 기반의 실시간 물류센터 관제 대시보드.
FMS 서버(`:8080`)와 REST + WebSocket으로 통신한다.

---

## 기술 스택

| 분류 | 라이브러리 |
|------|-----------|
| 프레임워크 | Next.js 15 (App Router) |
| 렌더링 | React 19 |
| 아이소메트릭 뷰 | React Three Fiber + Three.js |
| 3D 유틸 | @react-three/drei |
| 상태 관리 | Zustand |
| 서버 통신 | REST (fetch) + WebSocket (native) |
| 스타일 | Tailwind CSS |
| UI 컴포넌트 | shadcn/ui |

---

## 핵심 기능: 아이소메트릭 2.5D 창고 뷰

### 비주얼 방향성

레퍼런스: `example_isometric3.png` (디지털 투인 스타일)

- 플랫/만화 쉐이딩 — Three.js 기본 PBR의 반질거리는 느낌 없음
- 구역 라벨, 로봇 상태 아이콘을 씬 위에 HTML로 오버레이
- 로봇 이동 경로를 선으로 표시
- 실제 로봇 모델(`giraffe_bot`) Unity → GLTF export 후 씬에 배치

### 재질 선택

Three.js "도자기 느낌"은 `MeshStandardMaterial`(PBR) 때문이다.
재질을 `MeshToonMaterial`로 교체하면 레퍼런스 이미지와 동일한 플랫 스타일이 나온다.

```
MeshStandardMaterial  →  반질반질한 PBR 렌더링  ❌
MeshToonMaterial      →  플랫/만화 쉐이딩       ✅
```

### 카메라 설정

```
OrthographicCamera
  - 방위각(azimuth):   45°
  - 고도각(elevation): 35.26°  (true isometric)
  - 줌 / 패닝: MapControls (터치 + 마우스)
```

### 좌표 변환

WebSocket / DB의 ROS2 좌표 → Three.js 씬 좌표

```
scene_x =  ros_x
scene_y =  0        (바닥 고정)
scene_z = -ros_y    (ROS2 Y → Three.js -Z)
```

---

## 3D 씬 구성 요소

| 오브젝트 | Three.js 표현 | 재질 | 비고 |
|---------|--------------|------|------|
| 바닥 | `PlaneGeometry` | `MeshToonMaterial` | 창고 영역 |
| 선반 | `InstancedMesh` × 256 | `MeshToonMaterial` | 카테고리별 색상, draw call 1회 |
| Tote | 선반 클릭 시에만 표시 | `MeshToonMaterial` | 색상 25종 (tote_color_map) |
| 카트 | GLTF (giraffe_bot) | 원본 재질 유지 | 실시간 위치 + yaw 회전 |
| 이동 경로 | `Line2` (drei) | — | 카트별 궤적 |
| 구역 라벨 | `<Html>` (drei) | — | A~G 구역, CSS 스타일링 |
| 상태 아이콘 | `<Html>` (drei) | — | 카트 위 상태/배터리 표시 |

### 로봇 모델

`giraffe_bot.png`에 표시된 실제 로봇을 Unity에서 GLTF로 export해서 사용한다.

```
Unity export → giraffe_bot.glb → web/public/models/giraffe_bot.glb
                                        ↓
                               useGLTF('models/giraffe_bot.glb')
```

---

## 화면 구성 (태블릿 가로 기준)

```
┌──────────────────────────────────────────────────────┐
│  상단 바: 서버 연결 상태 / 현재 시각                    │
├────────────────────────────┬─────────────────────────┤
│                            │  카트 목록 패널           │
│                            │  ┌──────────────────┐   │
│                            │  │ 카트 #1  ██████ │   │
│   아이소메트릭 창고 뷰       │  │ 이동중   87%    │   │
│   (Three.js Toon)          │  ├──────────────────┤   │
│                            │  │ 카트 #2  ██████ │   │
│   선반 / 카트(GLTF) / 경로  │  │ 대기중   92%    │   │
│   실시간 렌더링              │  └──────────────────┘   │
│                            │                         │
│                            │  미션 패널               │
│                            │  ┌──────────────────┐   │
│                            │  │ 진행 중 미션 목록  │   │
│                            │  └──────────────────┘   │
├────────────────────────────┴─────────────────────────┤
│  하단 바: 긴급 정지 버튼 / 알림                         │
└──────────────────────────────────────────────────────┘
```

---

## WebSocket 데이터 흐름

```
FMS Server :8080/ws/carts
  │
  │  JSON 수신 (카트 상태)
  ▼
Zustand (useCartStore)
  │
  ├→ 카트 Mesh position + yaw 업데이트
  │    └→ useFrame() lerp 보간으로 부드러운 이동
  │
  └→ 우측 패널 카트 목록 / 배터리 / 상태 텍스트 갱신
```

```typescript
interface CartState {
  cart_id: number
  x: number
  y: number
  yaw: number
  state: 'CART_STATE_IDLE' | 'CART_STATE_MOVING' | 'CART_STATE_AVOIDING'
        | 'CART_STATE_WORKING' | 'CART_STATE_CHARGING' | 'CART_STATE_ERROR'
  battery_level: number
}
```

---

## 디렉토리 구조 (예정)

```
web/
├── public/
│   └── models/
│       └── giraffe_bot.glb       ← Unity export 로봇 모델
├── app/
│   ├── layout.tsx
│   └── page.tsx                  ← 단일 페이지 (태블릿 뷰)
├── components/
│   ├── scene/
│   │   ├── WarehouseScene.tsx    ← R3F Canvas + OrthographicCamera
│   │   ├── Shelves.tsx           ← InstancedMesh + MeshToonMaterial
│   │   ├── Cart.tsx              ← GLTF 로봇 + lerp 이동
│   │   ├── CartPath.tsx          ← 이동 경로 Line2
│   │   └── Floor.tsx
│   ├── panels/
│   │   ├── CartListPanel.tsx
│   │   └── MissionPanel.tsx
│   └── ui/                       ← shadcn/ui 공통 컴포넌트
├── stores/
│   └── useCartStore.ts           ← Zustand (WebSocket 수신 상태)
├── hooks/
│   └── useCartWebSocket.ts       ← WebSocket 연결 및 메시지 핸들링
└── lib/
    └── coords.ts                 ← ROS2 ↔ Three.js 좌표 변환
```

---

## 구현 순서

- [ ] Next.js 프로젝트 세팅 (Tailwind, shadcn/ui)
- [ ] 기본 태블릿 레이아웃 (좌: 뷰, 우: 패널)
- [ ] R3F Canvas + OrthographicCamera + MeshToonMaterial 세팅
- [ ] 창고 바닥 + 선반 배치 (InstancedMesh, 정적)
- [ ] 구역 라벨 HTML 오버레이
- [ ] giraffe_bot.glb 로드 + 씬 배치
- [ ] Zustand store + WebSocket 훅 연결
- [ ] 카트 실시간 위치 업데이트 (lerp + yaw 회전)
- [ ] 카트 이동 경로 Line2 표시
- [ ] 카트 목록 패널 / 배터리 / 상태 표시
- [ ] 미션 패널 (진행 중 미션 조회)
- [ ] 선반 클릭 시 Tote 상세 표시
- [ ] 긴급 정지 버튼 (REST POST)

---

## 실행

```bash
cd web
npm install
npm run dev
```

접속: `http://localhost:3000`
