# convert_meshes_to_glb

[English](README.md)

把任意 URDF 引用的 DAE/STL 网格转换成 GLB，输出一个自包含目录，供前端 URDF 查看器直接加载。

工具不依赖任何描述包，转换结果也不写入描述包的源码目录。描述包可以通过通用扩展点 `robot_description_generators` 在编译时自动生成，不需要写本包的名字；也可以不接入，由用户手动执行命令。

| 文件 | 作用 |
|---|---|
| `scripts/urdf_to_glb.py` | 解析 URDF 中的网格引用、并行调用 `mesh_to_glb`、改写 URDF 路径 |
| `src/mesh_to_glb.cpp` | `mesh_to_glb <输入> <输出.glb>`：用 Assimp 读取单个 DAE/STL 并导出 GLB。几何与 RViz 一致：和 RViz 一样忽略 COLLADA 的 `<up_axis>`，保留节点变换（如 `<unit>` 缩放）。材质导出为 `KHR_materials_unlit` |
| `cmake/convert_meshes_to_glb-extras.cmake` | 提供 CMake 函数 `convert_meshes_to_glb()`，并向扩展点注册扩展 |
| `cmake/convert_meshes_to_glb_extension.cmake` | 扩展点 `robot_description_generators` 执行的文件 |
| `test/` | pytest 测试，`colcon test` 时运行 |

## 依赖与编译

这是一个 ROS 2 功能包（ament_cmake）。放进工作空间的 `src/` 后：

```sh
rosdep install --from-paths src/convert_meshes_to_glb -y   # 安装 libassimp-dev
colcon build --packages-select convert_meshes_to_glb
source install/setup.bash
```

## 用法

### 编译时自动生成（推荐）

本包属于包组 `robot_description_generators`：`package.xml` 里有 `<member_of_group>`，注册了同名的 ament 资源，CMake 配置里还向同名的 ament 扩展点注册了扩展。描述包只需执行这个扩展点，不需要写本包的名字，以后其他生成器加入同一组也会自动执行。

描述包 `package.xml`（放在 `<export>` 之前）：

```xml
<group_depend>robot_description_generators</group_depend>
```

描述包 `CMakeLists.txt`：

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

- `group_depend`（REP 149）让 colcon 在工作空间里有组成员时先编译它们；rosdep 不解析包组，不会要求安装。没有任何生成器时描述包照常编译。
- 最后几行让工作空间里首次安装新包时（安装目录出现新的包目录）描述包重新配置，所以之后加入的生成器在下一次编译即生效；平时不会重新配置。
- 扩展点执行时，本包转换描述包 `urdf/*.urdf`，默认跳过 `*_collision.urdf`；在 `ament_execute_extensions` 之前设置 `convert_meshes_to_glb_EXCLUDE` 可改。
- 结果生成在 build 目录，再安装到 `share/<包>/urdf/`，布局与下面的手动方式相同。源码目录不变，colcon 会跟踪这些文件：删除 `install/` 后重新编译即可恢复，打包时也会带上。
- `urdf/` 下任意文件变化后，下次编译自动重跑；只有内容变了的网格会重新转换。被引用的其他包的网格变化不会触发重跑。

也可以不走扩展点，直接调用函数：`find_package(convert_meshes_to_glb REQUIRED)` 后 `convert_meshes_to_glb([EXCLUDE <通配>...] [SUFFIX <文本>])`。

### 新的生成器如何加入

1. `package.xml` 加 `<member_of_group>robot_description_generators</member_of_group>`。
2. `CMakeLists.txt` 加 `ament_index_register_resource("robot_description_generators")`。
3. 在随 `find_package` 加载的 extras 里 `ament_register_extension("robot_description_generators" "<包名>" "<文件>.cmake")`，该文件在描述包的 CMake 作用域里执行，可用 `CMAKE_CURRENT_SOURCE_DIR`、`PROJECT_NAME`。

### 手动转换已安装的描述包

只需给出描述包名。工具通过 ament 索引找到该包已安装的 `share` 目录，转换其中 `urdf/*.urdf`，结果写在同一 `urdf/` 下、原文件旁边：

```sh
source install/setup.bash
ros2 run convert_meshes_to_glb urdf_to_glb my_robot_description --exclude '*_collision.urdf'
```

```text
install/my_robot_description/share/my_robot_description/urdf/
├── <model>.urdf                      # 原样，不改
├── <model>_glb.urdf                  # 新增
└── meshes/base/
    ├── base_link.dae                 # 原样，不改
    └── base_link_dae.glb             # 新增
```

- 只在原文件名上加后缀（默认 `_glb`，可用 `--suffix` 改）：`package://my_robot_description/urdf/meshes/base/base_link.dae` 变成 `package://my_robot_description/urdf/meshes/base/base_link_dae.glb`。RViz、`ros2 pkg prefix` 等 ROS 工具无需重新编译即可找到。
- 转换后的 URDF 路径：`$(ros2 pkg prefix my_robot_description)/share/my_robot_description/urdf/<model>_glb.urdf`。
- 已经以后缀结尾的 URDF（上次的输出）会被跳过，不会生成 `<model>_glb_glb.urdf`。
- URDF 若引用了其他包、或本包 `urdf/` 之外的网格，这部分放在 `urdf/meshes/<包名>/<包内路径>`。若与本包网格路径重名，工具报错退出。
- 结果只在 install 里，源码目录不变。`--symlink-install` 时也只新增文件，不会经由符号链接写进源码。
- 描述包的 launch 若按 `urdf/*.urdf` 列出模型，`<model>_glb` 也会出现在可选项里；初始配置等需要 launch 能处理带后缀的模型名。
- 重新编译描述包不会删掉这些文件，但删除 `install/` 后需重跑。URDF 或网格有改动时也需重跑。
- `--exclude` 按文件名通配跳过 URDF，可重复，例如只要视觉模型时排除 `*_collision.urdf`。
- 包装在没有写权限的位置（如 `/opt/ros`）时会报错，此时用 `--out` 指定目录，输出布局不变，网格引用仍是 `package://<包>/urdf/...`。
- `--package <包>=<源码目录> --out <目录>` 可以直接转换源码里的包，CMake 函数就是这样调用的。

### 转换任意 URDF 文件

```sh
ros2 run convert_meshes_to_glb urdf_to_glb <urdf>... --out <输出目录>
```

输出目录里网格引用默认写相对路径 `meshes/...`，整个目录可直接拷给前端静态服务；前端只认 `package://` 时加 `--package-name`。

| 参数 | 说明 |
|---|---|
| `<包名>` 或 `<urdf>...` | 一个包名（通过 `--package` 或 ament 索引查找），或一个及以上 URDF 文件。xacro 请先展开成 URDF |
| `--out` | 输出目录。包名方式默认 `<share>/urdf`；URDF 文件方式必填 |
| `--exclude PATTERN` | 包名方式下跳过匹配的 URDF 文件名，可重复 |
| `--suffix` | 插在输出 URDF 的 `.urdf` 前，默认 `_glb` |
| `--package NAME=DIR` | 指定 `package://NAME` 对应的目录，可重复。未指定时查 ament 索引 |
| `--package-name NAME` | 仅 URDF 文件方式：网格写成 `package://NAME/meshes/...` |
| `--yes` | 覆盖不是本工具生成的已有文件，不询问 |
| `--jobs N` | 并行转换的进程数，默认 CPU 核数 |

网格引用支持 `package://`、`file://`、绝对路径，以及相对于 URDF 文件的路径。一个 URDF 的网格可以来自多个包。

## 命名规则

- DAE 写成 `<名字>_dae.glb`，STL 写成 `<名字>_stl.glb`。其他格式的网格原样复制。
- `package://<包>/<路径>` 的网格放在 `meshes/<包>/<路径>`；包名方式下，被转换包 `urdf/` 下的网格放在相对 `urdf/` 的路径。不来自包的网格放在 `meshes/_file/<绝对路径>`。
- 多个 URDF 输出到同一目录时共享网格。
- 只有 `<mesh filename=...>` 被改写，URDF 其余内容不变。

## 材质

Assimp 默认导出 `KHR_materials_pbrSpecularGlossiness`，前端 three.js 渲染出来几乎全黑。因此材质一律导出为 `KHR_materials_unlit`，颜色取 DAE 的 diffuse；STL 没有材质，统一为浅灰 `0.8`。

## 增量、覆盖与校验

输出目录里的 `.urdf_to_glb.json` 记录上次生成的每个文件及其源文件的 sha256，以及 `mesh_to_glb` 的哈希：

- 源网格内容不变就跳过，按内容判断，不受修改时间影响；`mesh_to_glb` 变了则全部重新转换。
- 上次生成、这次不再被引用的文件会被删除，只删清单里登记过的文件。
- 清单里登记的文件直接覆盖；其他已存在的同名文件先列出并询问，回答 `y` 才写入。标准输入不是终端时直接退出，需加 `--yes`。源 URDF 和源网格不会被覆盖。

`mesh_to_glb` 无法读取或导出网格时打印 `FAIL` 并以非零状态退出。网格先转换到 `<输出>.tmp`，全部成功后才替换正式文件并写 URDF；任一失败则删除临时文件、不写任何文件，脚本以状态 1 退出。

## 限制

- 和 RViz 一样忽略 COLLADA 的 `<up_axis>`：URDF 网格本就应在连杆坐标系下，RViz 显示的也是这个。
- 带外部贴图的 DAE 未验证。
- xacro 需先展开成 URDF。

## 测试

```sh
colcon build --packages-select convert_meshes_to_glb
colcon test --packages-select convert_meshes_to_glb
colcon test-result --verbose
```

包含 ament lint（copyright、cpplint、uncrustify、flake8、pep257 等）和 `test/test_urdf_to_glb.py`。直接用 pytest 运行时，需转换网格的用例要求环境变量 `MESH_TO_GLB_BINARY` 指向编译出的 `mesh_to_glb`，否则跳过；CMake 扩展点用例还需 `CONVERT_MESHES_TO_GLB_PREFIX` 指向已安装本包的安装前缀。若 pytest 测试被跳过且提示插件加载失败，先 `export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` 再编译和测试。
