/**
 * ROS2 좌표 (x, y) → Three.js 씬 좌표 변환
 *
 * ROS2: 바닥 평면 = X/Y
 * Three.js: Y-up, 바닥 평면 = X/Z
 *
 * 변환: scene_x = ros_x, scene_y = 0, scene_z = -ros_y
 */
export function rosToScene(
  rosX: number,
  rosY: number,
  height = 0,
): [number, number, number] {
  return [rosX, height, -rosY]
}

/**
 * Three.js 씬 좌표 → ROS2 좌표 역변환
 */
export function sceneToRos(
  sceneX: number,
  sceneZ: number,
): [number, number] {
  return [sceneX, -sceneZ]
}
