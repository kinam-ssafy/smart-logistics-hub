cmake_minimum_required(VERSION 3.8)
project(giraffe_bot_slam)

find_package(ament_cmake REQUIRED)

# Install launch files
install(DIRECTORY launch config rviz scripts
  DESTINATION share/${PROJECT_NAME}
)

# Install scripts as executables
install(PROGRAMS
  scripts/fake_odom_publisher.py
  scripts/merge_scans.py
  scripts/save_map.sh
  DESTINATION lib/${PROJECT_NAME}
)

ament_package()
