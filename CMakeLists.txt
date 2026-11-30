cmake_minimum_required(VERSION 3.8)
project(convert_meshes_to_glb)

find_package(ament_cmake REQUIRED)
find_package(assimp REQUIRED)

add_executable(mesh_to_glb src/mesh_to_glb.cpp)
target_compile_features(mesh_to_glb PRIVATE cxx_std_14)
target_link_libraries(mesh_to_glb assimp::assimp)

install(TARGETS mesh_to_glb DESTINATION lib/${PROJECT_NAME})
install(PROGRAMS scripts/urdf_to_glb.py DESTINATION lib/${PROJECT_NAME} RENAME urdf_to_glb)
install(FILES cmake/convert_meshes_to_glb_extension.cmake DESTINATION share/${PROJECT_NAME}/cmake)

# Discoverable by description packages that run the robot_description_generators
# extension point (see README).
ament_index_register_resource("robot_description_generators")

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  ament_lint_auto_find_test_dependencies()

  find_package(ament_cmake_pytest REQUIRED)
  ament_add_pytest_test(test_urdf_to_glb test
    ENV
      MESH_TO_GLB_BINARY=$<TARGET_FILE:mesh_to_glb>
      CONVERT_MESHES_TO_GLB_PREFIX=${CMAKE_INSTALL_PREFIX})
endif()

ament_package(CONFIG_EXTRAS cmake/convert_meshes_to_glb-extras.cmake)
