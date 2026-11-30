# convert_meshes_to_glb

[中文](README.zh-CN.md)

Converts the DAE/STL meshes referenced by any URDF into GLB and writes a self-contained directory that a web URDF viewer can load directly.

The tool depends on no description package and never writes into a description package's source tree. A description package can generate the GLB files at build time through the generic extension point `robot_description_generators`, without naming this package, or users can run the command by hand.

| File | Purpose |
|---|---|
| `scripts/urdf_to_glb.py` | Parses mesh references in URDF files, runs `mesh_to_glb` in parallel, rewrites URDF paths |
| `src/mesh_to_glb.cpp` | `mesh_to_glb <input> <output.glb>`: reads one DAE/STL with Assimp and exports GLB. Geometry matches RViz: like RViz it ignores the COLLADA `<up_axis>` and keeps node transforms such as the `<unit>` scale. Materials are exported as `KHR_materials_unlit` |
| `cmake/convert_meshes_to_glb-extras.cmake` | Provides the CMake function `convert_meshes_to_glb()` and registers the extension for the extension point |
| `cmake/convert_meshes_to_glb_extension.cmake` | File run by the `robot_description_generators` extension point |
| `test/` | pytest tests, run by `colcon test` |

## Dependencies and build

This is a ROS 2 package (ament_cmake). Put it under `src/` of a workspace, then:

```sh
rosdep install --from-paths src/convert_meshes_to_glb -y   # installs libassimp-dev
colcon build --packages-select convert_meshes_to_glb
source install/setup.bash
```

## Usage

### Generate at build time (recommended)

This package is a member of the package group `robot_description_generators`: its `package.xml` has `<member_of_group>`, it registers an ament resource of that name, and its CMake config registers an extension for the ament extension point of that name. A description package only runs the extension point and never names this package; other generators that join the group later run as well.

Description package `package.xml` (before `<export>`):

```xml
<group_depend>robot_description_generators</group_depend>
```

Description package `CMakeLists.txt`:

```cmake
ament_index_get_resources(_generators "robot_description_generators")
foreach(_generator IN LISTS _generators)
  find_package(${_generator} REQUIRED)
endforeach()
ament_execute_extensions(robot_description_generators)
# Re-run CMake when a package is first installed into this workspace.
get_filename_component(_install_base "${CMAKE_INSTALL_PREFIX}" DIRECTORY)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${_install_base}")
if(IS_DIRECTORY "${CMAKE_INSTALL_PREFIX}/share/ament_index/resource_index/packages")
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    "${CMAKE_INSTALL_PREFIX}/share/ament_index/resource_index/packages")
endif()
```

- `group_depend` (REP 149) makes colcon build the group members first when they are in the workspace. rosdep does not resolve package groups, so it never asks for them. Without any generator the description package builds as before.
- The last lines reconfigure the description package when a new package is first installed into the workspace (a new package directory appears in the install space), so a generator added later takes effect on the next build. Normal builds do not reconfigure.
- When the extension point runs, this package converts `urdf/*.urdf` of the description package and skips `*_collision.urdf` by default. Set `convert_meshes_to_glb_EXCLUDE` before `ament_execute_extensions` to change that.
- The output is generated in the build directory and installed to `share/<package>/urdf/`, in the same layout as the manual mode below. The source tree is untouched and colcon tracks the files: after deleting `install/` a rebuild restores them, and packaging includes them.
- After any file under `urdf/` changes, the next build reruns the conversion, and only meshes whose content changed are converted again. Changes to meshes of other referenced packages do not trigger a rerun.

Without the extension point, call the function directly: `find_package(convert_meshes_to_glb REQUIRED)`, then `convert_meshes_to_glb([EXCLUDE <glob>...] [SUFFIX <text>])`.

### Adding another generator

1. Add `<member_of_group>robot_description_generators</member_of_group>` to `package.xml`.
2. Add `ament_index_register_resource("robot_description_generators")` to `CMakeLists.txt`.
3. In the extras loaded by `find_package`, call `ament_register_extension("robot_description_generators" "<package>" "<file>.cmake")`. The file runs in the CMake scope of the description package and can use `CMAKE_CURRENT_SOURCE_DIR` and `PROJECT_NAME`.

### Convert an installed description package by hand

Give the package name. The tool finds the installed `share` directory through the ament index, converts its `urdf/*.urdf`, and writes the result into the same `urdf/`, next to the originals:

```sh
source install/setup.bash
ros2 run convert_meshes_to_glb urdf_to_glb my_robot_description --exclude '*_collision.urdf'
```

```text
install/my_robot_description/share/my_robot_description/urdf/
├── <model>.urdf                      # unchanged
├── <model>_glb.urdf                  # added
└── meshes/base/
    ├── base_link.dae                 # unchanged
    └── base_link_dae.glb             # added
```

- Only a suffix is added to the original file name (default `_glb`, see `--suffix`): `package://my_robot_description/urdf/meshes/base/base_link.dae` becomes `package://my_robot_description/urdf/meshes/base/base_link_dae.glb`. RViz, `ros2 pkg prefix` and other ROS tools find it without a rebuild.
- Converted URDF path: `$(ros2 pkg prefix my_robot_description)/share/my_robot_description/urdf/<model>_glb.urdf`.
- URDF files that already end with the suffix (earlier output) are skipped, so no `<model>_glb_glb.urdf` is created.
- Meshes from other packages, or from outside `urdf/` of this package, go to `urdf/meshes/<package>/<path in package>`. If such a path collides with a mesh of this package, the tool exits with an error.
- The result lives only in the install space; the source tree is unchanged. With `--symlink-install` the tool only adds files and never writes into the source through a symlink.
- If the description package's launch file lists models from `urdf/*.urdf`, `<model>_glb` appears among the choices; its initial configuration needs a launch file that handles suffixed model names.
- Rebuilding the description package keeps these files, but after deleting `install/` the command must be run again. Run it again as well after URDF or mesh changes.
- `--exclude` skips URDF files by file name glob and can be repeated, for example `*_collision.urdf` to keep only visual models.
- If the package is installed somewhere without write access (such as `/opt/ros`), the tool exits with an error; use `--out` to choose a directory. The layout stays the same and mesh references stay `package://<package>/urdf/...`.
- `--package <package>=<source dir> --out <dir>` converts a package straight from its source; the CMake function calls it this way.

### Convert any URDF files

```sh
ros2 run convert_meshes_to_glb urdf_to_glb <urdf>... --out <output dir>
```

Mesh references in the output use relative paths `meshes/...`, so the whole directory can be copied to a static web server. If the viewer only accepts `package://`, add `--package-name`.

| Argument | Description |
|---|---|
| `<package>` or `<urdf>...` | A package name (looked up through `--package` or the ament index), or one or more URDF files. Expand xacro to URDF first |
| `--out` | Output directory. Defaults to `<share>/urdf` for a package; required for URDF files |
| `--exclude PATTERN` | For a package: skip URDF file names matching the glob. Can be repeated |
| `--suffix` | Text inserted before `.urdf` of output URDF files, default `_glb` |
| `--package NAME=DIR` | Directory of `package://NAME`. Can be repeated. Otherwise the ament index is used |
| `--package-name NAME` | For URDF files only: write meshes as `package://NAME/meshes/...` |
| `--yes` | Overwrite existing files that this tool did not create, without asking |
| `--jobs N` | Number of parallel conversions, default the CPU count |

Mesh references may use `package://`, `file://`, absolute paths, or paths relative to the URDF file. Meshes of one URDF can come from several packages.

## Naming

- A DAE becomes `<name>_dae.glb`, an STL becomes `<name>_stl.glb`. Meshes in other formats are copied unchanged.
- A mesh `package://<package>/<path>` goes to `meshes/<package>/<path>`; for a package, meshes under its own `urdf/` keep their path relative to `urdf/`. Meshes not from a package go to `meshes/_file/<absolute path>`.
- URDF files written to the same directory share meshes.
- Only `<mesh filename=...>` is rewritten; the rest of the URDF is unchanged.

## Materials

Assimp exports `KHR_materials_pbrSpecularGlossiness` by default, which the web viewer's three.js renders almost black. Materials are therefore exported as `KHR_materials_unlit` with the DAE diffuse color; STL files have no material and get light grey `0.8`.

## Incremental runs, overwrites and checks

`.urdf_to_glb.json` in the output directory records every file of the last run with the sha256 of its source, plus the hash of `mesh_to_glb`:

- A mesh whose source content is unchanged is skipped. The check uses content, not modification times. When `mesh_to_glb` changes, everything is converted again.
- Files of the last run that are no longer referenced are deleted. Only files recorded in the manifest are deleted.
- Recorded files are overwritten directly. Other existing files with the same name are listed first, with a prompt; only `y` writes them. When standard input is not a terminal the tool exits instead, unless `--yes` is given. Source URDF files and meshes are never overwritten.

If `mesh_to_glb` cannot import or export a mesh, it prints `FAIL` and exits non-zero. Meshes are converted to `<output>.tmp` first; only when all succeed are the files renamed and the URDF files written. If any fails, the temporary files are deleted, nothing is written, and the script exits with status 1.

## Limitations

- The COLLADA `<up_axis>` is ignored, as in RViz: URDF meshes must already be in the link frame, which is also what RViz shows.
- DAE files with external textures are untested.
- xacro must be expanded to URDF first.

## Tests

```sh
colcon build --packages-select convert_meshes_to_glb
colcon test --packages-select convert_meshes_to_glb
colcon test-result --verbose
```

This runs ament lint (copyright, cpplint, uncrustify, flake8, pep257 and others) and `test/test_urdf_to_glb.py`. When running pytest directly, tests that convert meshes need `MESH_TO_GLB_BINARY` set to the built `mesh_to_glb`, and are skipped otherwise; the CMake extension point test also needs `CONVERT_MESHES_TO_GLB_PREFIX` set to an install prefix that contains this package. If pytest tests are skipped with a plugin loading error, `export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` before building and testing.
