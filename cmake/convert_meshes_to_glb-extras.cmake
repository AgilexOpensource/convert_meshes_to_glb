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

get_filename_component(_convert_meshes_to_glb_lib
  "${convert_meshes_to_glb_DIR}/../../../lib/convert_meshes_to_glb" ABSOLUTE)

# convert_meshes_to_glb([EXCLUDE <glob>...] [SUFFIX <text>])
#
# Convert the meshes of urdf/*.urdf of the calling package to GLB at build time and
# install <model><SUFFIX>.urdf plus the GLB files into share/<package>/urdf, next to the
# originals. Only meshes whose content changed are converted again.
function(convert_meshes_to_glb)
  cmake_parse_arguments(ARG "" "SUFFIX" "EXCLUDE" ${ARGN})
  if(ARG_UNPARSED_ARGUMENTS)
    message(FATAL_ERROR
      "convert_meshes_to_glb() got unknown arguments: ${ARG_UNPARSED_ARGUMENTS}")
  endif()
  if(NOT DEFINED ARG_SUFFIX)
    set(ARG_SUFFIX "_glb")
  endif()

  set(tool "${_convert_meshes_to_glb_lib}/urdf_to_glb")
  set(binary "${_convert_meshes_to_glb_lib}/mesh_to_glb")
  set(out "${CMAKE_CURRENT_BINARY_DIR}/convert_meshes_to_glb/urdf")
  set(stamp "${CMAKE_CURRENT_BINARY_DIR}/convert_meshes_to_glb.stamp")
  file(MAKE_DIRECTORY "${out}")
  file(GLOB_RECURSE inputs CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/urdf/*")

  set(excludes)
  foreach(pattern IN LISTS ARG_EXCLUDE)
    list(APPEND excludes --exclude "${pattern}")
  endforeach()

  add_custom_command(
    OUTPUT "${stamp}"
    COMMAND "${tool}" "${PROJECT_NAME}"
      --package "${PROJECT_NAME}=${CMAKE_CURRENT_SOURCE_DIR}"
      --out "${out}" --suffix "${ARG_SUFFIX}" ${excludes} --yes
    COMMAND "${CMAKE_COMMAND}" -E touch "${stamp}"
    DEPENDS ${inputs} "${tool}" "${binary}"
    COMMENT "Converting ${PROJECT_NAME} meshes to GLB"
    VERBATIM)
  add_custom_target(${PROJECT_NAME}_glb ALL DEPENDS "${stamp}")

  install(
    DIRECTORY "${out}/"
    DESTINATION share/${PROJECT_NAME}/urdf
    PATTERN ".urdf_to_glb.json" EXCLUDE)
endfunction()

ament_register_extension("robot_description_generators" "convert_meshes_to_glb"
  "convert_meshes_to_glb_extension.cmake")
