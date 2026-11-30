# Copyright 2026 Agilex Robotics
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# Included by ament_execute_extensions(robot_description_generators) in a description
# package. Converts its urdf/*.urdf with the defaults below; set
# convert_meshes_to_glb_EXCLUDE before the call to change the skipped files.
if(NOT DEFINED convert_meshes_to_glb_EXCLUDE)
  set(convert_meshes_to_glb_EXCLUDE "*_collision.urdf")
endif()
if(IS_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/urdf")
  convert_meshes_to_glb(EXCLUDE ${convert_meshes_to_glb_EXCLUDE})
endif()
