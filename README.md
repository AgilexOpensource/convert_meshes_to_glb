# DAE/STL 转 GLB

这个目录里的两个源文件一起用。只运行 Python 脚本，它会在二进制比 C++ 源文件旧时自动编译。

| 文件 | 作用 |
|---|---|
| `convert_meshes_to_glb.py` | 扫描网格、调用转换、改写 URDF 路径、把材质改成 `KHR_materials_unlit` |
| `convert_meshes_to_glb.cpp` | 用 Assimp 读取 DAE/STL 并导出 GLB。顶点坐标不改。DAE 根节点上的 Z-up 旋转会被清成单位矩阵 |

运行后本目录还会出现两个生成文件，不用手改：

- `convert_meshes_to_glb`：编译出的程序
- `convert_meshes_to_glb.jobs`：本次的源路径和目标路径

## 依赖

```sh
sudo apt install g++ libassimp-dev
```

## 用法

`--src` 和 `--dst` 都要传入。脚本不设默认目录。每个路径可以是包目录，也可以直接是其中的 `urdf` 目录：

- 路径下有子目录 `urdf/` 时，使用这个子目录
- 否则路径本身有 `*.urdf` 或子目录 `meshes/` 时，这个路径就是 `urdf` 目录
- 两种都不是时报错退出，不写文件

下面两条等价：

```sh
python3 convert_meshes_to_glb.py --src <包目录> --dst <包目录>
python3 convert_meshes_to_glb.py --src <包目录>/urdf --dst <包目录>/urdf
```

源和目标可以各用一种。目标还不存在时跟随源：源是包目录，就在目标下建立 `urdf/`；源是 `urdf` 目录，就把目标本身当作 `urdf` 目录。目标已经存在但两种结构都不是，则报错，不写文件。`--materials-only` 也按同样规则定位已有的 `urdf` 目录，再改写其中的 GLB。

导出的 URDF 默认沿用源文件名。`--urdf-suffix` 把传入的文字插在 `.urdf` 前面，分隔符也由这次传入的文字决定。不传这个参数就没有后缀。

```sh
python3 convert_meshes_to_glb.py --src <源包目录> --dst <目标包目录> --urdf-suffix _glb
```

上面这条会把 `A.urdf` 写成 `A_glb.urdf`。`--ignore-suffix` 跳过文件名（不含 `.urdf`）已经以这段文字结尾的 URDF，避免再次导出时把 `A_glb.urdf` 写成 `A_glb_glb.urdf`。不传则不跳过。

```sh
python3 convert_meshes_to_glb.py \
  --src <包目录> --dst <包目录> \
  --urdf-suffix _glb --ignore-suffix _glb
```

目标里已有文件时，脚本先列出这些路径并询问 `覆盖以上文件？[y/n]`。回答 `y` 后才写入。其它回答会取消，已有文件和新文件都不写。没有已有目标时不询问。每个写完的文件打印 `覆盖 <路径>` 或 `新增 <路径>`。标准输入不是终端时不会默认覆盖。

`--materials-only` 不写 URDF，不能同时带 `--urdf-suffix` 或 `--ignore-suffix`。

只重写目标目录里已有 GLB 的材质，不再转换网格。这种跑法只需要 `--dst`：

```sh
python3 convert_meshes_to_glb.py --dst <目标包目录> --materials-only
```

成功时最后一行是 `materials rewritten: <数量>`。C++ 程序若发现 DAE 根矩阵不是预期的 Z-up，或 STL 根矩阵不是单位矩阵，会打印 `FAIL` 并以非零状态退出，避免写出和关节对不齐的模型。

## 例子

脚本读取 `urdf/*.urdf` 和 `urdf/meshes/` 下的 DAE、STL。`--src` 传包目录或直接传 `urdf` 目录都可以。网格在 URDF 中的路径是 `package://robo_description/urdf/meshes/...`。`package.xml` 和其他文件不参与转换，也不会被复制。

源目录：

```text
robo_description/
└── urdf/
    ├── robot.urdf
    └── meshes/
        └── arm/
            ├── link1.dae
            ├── link1.stl
            └── link2.stl
```

`robot.urdf` 里对应三条网格：

```xml
<mesh filename="package://robo_description/urdf/meshes/arm/link1.dae" />
<mesh filename="package://robo_description/urdf/meshes/arm/link1.stl" />
<mesh filename="package://robo_description/urdf/meshes/arm/link2.stl" />
```

`link1.dae` 导出为 `link1_dae.glb`，`link1.stl` 和 `link2.stl` 都导出为对应的 `_stl.glb`。有没有同名 DAE 不影响 STL 的文件名。在脚本所在目录执行：

```sh
python3 convert_meshes_to_glb.py \
  --src robo_description \
  --dst robo_description_glb \
  --urdf-suffix _glb
```

不传 `--urdf-suffix` 时，目标里的 URDF 仍叫 `robot.urdf`。上面这条把它写成 `robot_glb.urdf`。导出结果：

```text
robo_description_glb/
└── urdf/
    ├── robot_glb.urdf
    └── meshes/
        └── arm/
            ├── link1_dae.glb
            ├── link1_stl.glb
            └── link2_stl.glb
```

`robot_glb.urdf` 里的三条路径变成：

```xml
<mesh filename="package://robo_description/urdf/meshes/arm/link1_dae.glb" />
<mesh filename="package://robo_description/urdf/meshes/arm/link1_stl.glb" />
<mesh filename="package://robo_description/urdf/meshes/arm/link2_stl.glb" />
```

源目录和目标目录不同时，源目录保持原样。把 `--src` 换成 `robo_description/urdf`、`--dst` 换成 `robo_description_glb/urdf`，结果相同。

同一目录再次导出时，`--src` 和 `--dst` 传同一个包，并跳过已经带后缀的 URDF：

```sh
python3 convert_meshes_to_glb.py \
  --src robo_description \
  --dst robo_description \
  --urdf-suffix _glb \
  --ignore-suffix _glb
```

`robot.urdf` 和 `robot_collision.urdf` 会重新写成 `robot_glb.urdf`、`robot_collision_glb.urdf`。`robot_glb.urdf` 和 `robot_collision_glb.urdf` 被跳过。DAE 和 STL 全部重新转换，已有 GLB 不和源文件比较内容。这些已有 GLB 和 URDF 会先进入覆盖确认。

把 `robo_description` 里的 URDF 导出到同级目录 `urdf_glb` 时，`--src` 和 `--dst` 都传 `urdf` 这一层。源是 `urdf` 目录、目标还不存在时，目标本身就是导出目录，URDF 和网格直接写在 `urdf_glb/` 下。在脚本所在目录执行：

```sh
python3 convert_meshes_to_glb.py \
  --src robo_description/urdf \
  --dst robo_description/urdf_glb
```

`urdf/*.urdf` 按原文件名写入 `urdf_glb/`，包括 `robot_collision.urdf`。网格写到 `urdf_glb/meshes/`，DAE 为 `<名字>_dae.glb`，STL 为 `<名字>_stl.glb`。URDF 里只换扩展名，`package://` 前缀和 `urdf/meshes/` 这段路径保持原样。例如 `robot.urdf` 中：

```xml
<mesh filename="package://robo_description/urdf/meshes/arm/link1.dae" />
<mesh filename="package://robo_description/urdf/meshes/arm/link1.stl" />
<mesh filename="package://robo_description/urdf/meshes/arm/link2.stl" />
```

变成：

```xml
<mesh filename="package://robo_description/urdf/meshes/arm/link1_dae.glb" />
<mesh filename="package://robo_description/urdf/meshes/arm/link1_stl.glb" />
<mesh filename="package://robo_description/urdf/meshes/arm/link2_stl.glb" />
```

源目录保持原样。导出结果：

```text
robo_description/
├── urdf/
│   ├── robot.urdf
│   └── meshes/
│       └── arm/
│           ├── link1.dae
│           ├── link1.stl
│           └── link2.stl
└── urdf_glb/
    ├── robot.urdf
    └── meshes/
        └── arm/
            ├── link1_dae.glb
            ├── link1_stl.glb
            └── link2_stl.glb
```

## 输出规则

- DAE 变成 `<名字>_dae.glb`
- STL 变成 `<名字>_stl.glb`。旁边有没有同名 DAE 不影响这个名字
- 只在目标 `urdf` 目录写入 URDF 副本，并把其中的 `.dae`、`.stl` 换成上面的文件名。目录和 `package://` 前缀不动。源目录和目标目录不同时，源目录里的 URDF 和网格不动
- 不传 `--urdf-suffix` 时，URDF 副本与源文件同名。传入的后缀写在扩展名前面，例如 `_glb` 使 `A.urdf` 变成 `A_glb.urdf`
- `--ignore-suffix _glb` 不读取 `A_glb.urdf` 和 `A_collision_glb.urdf`。`A_collision.urdf` 仍会写成 `A_collision_glb.urdf`

## 为什么要这样转

查看器加载网格时会丢掉根节点的位移和旋转，再把整台机器人绕 X 轴转 -90 度。DAE 的 Z-up 修正写在这个根节点上，丢掉之后网格和关节对不齐。GLB 因此保留原始 Z-up 顶点，根节点保持单位矩阵。

Assimp 默认导出的高光-光泽度材质在当前灯光下几乎是黑的。脚本在导出后把材质改成 `KHR_materials_unlit`，查看器再把它换成已经用于 DAE 的 Phong 材质。
