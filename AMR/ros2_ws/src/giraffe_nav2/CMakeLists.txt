cmake_minimum_required(VERSION 3.5)
project(giraffe_nav2)

find_package(ament_cmake REQUIRED)

# Install config files
install(DIRECTORY config/
  DESTINATION share/${PROJECT_NAME}/config
)

# Install launch files
install(DIRECTORY launch/
  DESTINATION share/${PROJECT_NAME}/launch
)

# Install Python scripts
install(PROGRAMS scripts/fms_nav2_bridge.py
  DESTINATION lib/${PROJECT_NAME} RENAME fms_nav2_bridge)
install(PROGRAMS scripts/nav2_goal_test.py
  DESTINATION lib/${PROJECT_NAME} RENAME nav2_goal_test)
install(PROGRAMS scripts/initial_pose_setter.py
  DESTINATION lib/${PROJECT_NAME} RENAME initial_pose_setter)
install(PROGRAMS scripts/odom_to_tf.py
  DESTINATION lib/${PROJECT_NAME} RENAME odom_to_tf)

# Install proto files
install(DIRECTORY proto/
  DESTINATION share/${PROJECT_NAME}/proto
)

ament_package()
