cmake_minimum_required(VERSION 3.8)
project(sanehal_bringup)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

find_package(ament_cmake_auto REQUIRED)
ament_auto_find_build_dependencies()

install(PROGRAMS scripts/dxl_state.py DESTINATION lib/${PROJECT_NAME} RENAME dxl_state)

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  find_package(ament_lint_auto REQUIRED)
  find_package(launch_testing_ament_cmake REQUIRED)
  set(ament_cmake_copyright_FOUND TRUE)
  set(ament_cmake_cpplint_FOUND TRUE)
  ament_lint_auto_find_test_dependencies()
  add_launch_test(test/test_pointcloud_to_laserscan.py TIMEOUT 30)
  add_launch_test(test/test_robot_bringup.py TIMEOUT 45
    ENV ROS_DOMAIN_ID=109 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_STATIC_PEERS=)
  add_launch_test(test/test_dxl_state.py TIMEOUT 30
    ENV ROS_DOMAIN_ID=110 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_STATIC_PEERS=)
  ament_add_pytest_test(repository_contract test/test_repository_contract.py)
endif()

ament_auto_package(
  INSTALL_TO_SHARE
    config
    launch
)
