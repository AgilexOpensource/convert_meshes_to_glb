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

"""Tests for scripts/urdf_to_glb.py."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'urdf_to_glb.py'

STL = '''solid t
facet normal 0 0 1
 outer loop
  vertex 0 0 0
  vertex 1 0 0
  vertex 0 1 0
 endloop
endfacet
endsolid t
'''

DAE = '''<?xml version="1.0" encoding="utf-8"?>
<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">
  <asset><unit name="meter" meter="1"/><up_axis>{axis}</up_axis></asset>
  <library_effects><effect id="fx"><profile_COMMON><technique sid="t"><phong>
    <diffuse><color>1 1 1 1</color></diffuse>
    <specular><color>0.5 0.5 0.5 1</color></specular>
    <shininess><float>50</float></shininess>
  </phong></technique></profile_COMMON></effect></library_effects>
  <library_materials><material id="white"><instance_effect url="#fx"/></material>
  </library_materials>
  <library_geometries><geometry id="tri"><mesh>
    <source id="pos"><float_array id="pos-array" count="9">0 0 0 1 0 0 0 1 0</float_array>
      <technique_common><accessor source="#pos-array" count="3" stride="3">
        <param name="X" type="float"/><param name="Y" type="float"/>
        <param name="Z" type="float"/>
      </accessor></technique_common></source>
    <vertices id="verts"><input semantic="POSITION" source="#pos"/></vertices>
    <triangles count="1" material="m">
      <input semantic="VERTEX" source="#verts" offset="0"/><p>0 1 2</p>
    </triangles>
  </mesh></geometry></library_geometries>
  <library_visual_scenes><visual_scene id="scene">
    <node id="n"><instance_geometry url="#tri"><bind_material><technique_common>
      <instance_material symbol="m" target="#white"/>
    </technique_common></bind_material></instance_geometry></node>
  </visual_scene></library_visual_scenes>
  <scene><instance_visual_scene url="#scene"/></scene>
</COLLADA>
'''


def _urdf(*meshes):
    visuals = ''.join(
        f'<visual><geometry><mesh filename="{m}"/></geometry></visual>' for m in meshes)
    return f'<robot name="r"><link name="a">{visuals}</link></robot>\n'


def _document(path):
    data = path.read_bytes()
    length = int.from_bytes(data[12:16], 'little')
    return json.loads(data[20:20 + length])


def _materials(path):
    document = _document(path)
    return document['extensionsUsed'], document['materials']


@pytest.fixture
def tool():
    spec = importlib.util.spec_from_file_location('urdf_to_glb', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


needs_binary = pytest.mark.skipif(
    not os.environ.get('MESH_TO_GLB_BINARY'),
    reason='set MESH_TO_GLB_BINARY to the built mesh_to_glb (colcon test does)')


def _run(tool, monkeypatch, *args):
    monkeypatch.setattr(sys, 'argv', ['urdf_to_glb', *map(str, args)])
    return tool.main()


@pytest.fixture
def package(tmp_path, monkeypatch):
    """Install a fake package 'fake' with one URDF under an ament prefix."""
    prefix = tmp_path / 'prefix'
    index = prefix / 'share' / 'ament_index' / 'resource_index' / 'packages'
    index.mkdir(parents=True)
    (index / 'fake').write_text('')
    urdf = prefix / 'share' / 'fake' / 'urdf'
    (urdf / 'meshes' / 'sub').mkdir(parents=True)
    (urdf / 'meshes' / 'sub' / 'a.stl').write_text(STL)
    (urdf / 'meshes' / 'b.DAE').write_text(DAE.format(axis='Z_UP'))
    (urdf / 'robot.urdf').write_text(_urdf(
        'package://fake/urdf/meshes/sub/a.stl', 'package://fake/urdf/meshes/b.DAE'))
    (urdf / 'robot_collision.urdf').write_text(_urdf('package://fake/urdf/meshes/sub/a.stl'))
    monkeypatch.setenv('AMENT_PREFIX_PATH', str(prefix))
    return urdf


@pytest.mark.parametrize('path, expected', [
    ('a/b.dae', 'a/b_dae.glb'),
    ('a/b.STL', 'a/b_stl.glb'),
    ('a/b.obj', 'a/b.obj'),
])
def test_glb_mesh_path(tool, path, expected):
    assert tool.glb_mesh_path(path) == expected


def test_resolve_mesh(tool, tmp_path):
    (tmp_path / 'p' / 'urdf' / 'meshes').mkdir(parents=True)
    (tmp_path / 'p' / 'urdf' / 'meshes' / 'a.stl').write_text(STL)
    (tmp_path / 'p' / 'b.dae').write_text('')
    packages = tool.package_resolver({'p': str(tmp_path / 'p')})
    resolve = tool.resolve_mesh

    assert resolve('package://p/urdf/meshes/a.stl', '', packages, 'p')[1] == \
        os.path.join('meshes', 'a_stl.glb')
    assert resolve('package://p/urdf/meshes/a.stl', '', packages)[1] == \
        os.path.join('meshes', 'p', 'urdf', 'meshes', 'a_stl.glb')
    assert resolve('package://p/b.dae', '', packages, 'p')[1] == \
        os.path.join('meshes', 'p', 'b_dae.glb')
    source, output = resolve('meshes/a.stl', str(tmp_path / 'p' / 'urdf'), packages)
    assert source == str(tmp_path / 'p' / 'urdf' / 'meshes' / 'a.stl')
    assert output.startswith(os.path.join('meshes', '_file', ''))
    assert resolve('file://' + source, '', packages)[0] == source

    for bad in ('package://p/../x.stl', 'http://x/a.stl', 'package://p/missing.stl'):
        with pytest.raises(ValueError):
            resolve(bad, '', packages)


def test_plan_shares_meshes_and_rejects_collisions(tool, tmp_path):
    (tmp_path / 'a.stl').write_text(STL)
    (tmp_path / 'one.urdf').write_text(_urdf('a.stl'))
    (tmp_path / 'two.urdf').write_text(_urdf('a.stl'))
    resolve = tool.package_resolver({})
    out = str(tmp_path / 'out')

    documents, meshes = tool.plan(
        [tmp_path / 'one.urdf', tmp_path / 'two.urdf'], out, '_glb', resolve, '')
    assert sorted(os.path.basename(d) for d in documents) == ['one_glb.urdf', 'two_glb.urdf']
    assert len(meshes) == 1
    with pytest.raises(ValueError):
        tool.plan([tmp_path / 'one.urdf'] * 2, out, '_glb', resolve, '')


@needs_binary
def test_convert_files(tool, tmp_path, monkeypatch):
    (tmp_path / 'a.stl').write_text(STL)
    (tmp_path / 'b.DAE').write_text(DAE.format(axis='Z_UP'))
    (tmp_path / 'r.urdf').write_text(_urdf('a.stl', 'b.DAE'))
    out = tmp_path / 'out'

    assert _run(tool, monkeypatch, tmp_path / 'r.urdf', '--out', out, '--jobs', 2) == 0
    text = (out / 'r_glb.urdf').read_text()
    glbs = sorted(p.name for p in out.rglob('*.glb'))
    assert glbs == ['a_stl.glb', 'b_dae.glb']
    for glb in out.rglob('*.glb'):
        used, materials = _materials(glb)
        assert 'KHR_materials_unlit' in used
        assert 'KHR_materials_pbrSpecularGlossiness' not in used
        color = materials[0]['pbrMetallicRoughness'].get('baseColorFactor', [1.0] * 4)
        # DAE keeps its white diffuse; STL has no material and gets light grey.
        expected = 1.0 if glb.name == 'b_dae.glb' else 0.8
        assert color[:3] == pytest.approx([expected] * 3)
        assert str(glb.relative_to(out)).replace(os.sep, '/') in text

    monkeypatch.setattr(sys.stdin, 'isatty', lambda: False)
    (out / '.urdf_to_glb.json').unlink()
    assert _run(tool, monkeypatch, tmp_path / 'r.urdf', '--out', out) == 1
    assert _run(tool, monkeypatch, tmp_path / 'r.urdf', '--out', out, '--yes') == 0


@needs_binary
def test_failed_mesh_writes_nothing(tool, tmp_path, monkeypatch):
    (tmp_path / 'a.stl').write_text(STL)
    (tmp_path / 'sub').mkdir()
    (tmp_path / 'sub' / 'bad.dae').write_text('not a collada file')
    (tmp_path / 'r.urdf').write_text(_urdf('a.stl', 'sub/bad.dae'))
    out = tmp_path / 'out'
    out.mkdir()
    assert _run(tool, monkeypatch, tmp_path / 'r.urdf', '--out', out) == 1
    assert not list(out.iterdir())


@needs_binary
def test_convert_package(tool, package, monkeypatch):
    assert _run(tool, monkeypatch, 'fake', '--exclude', '*_collision.urdf') == 0
    text = (package / 'robot_glb.urdf').read_text()
    assert 'package://fake/urdf/meshes/sub/a_stl.glb' in text
    assert 'package://fake/urdf/meshes/b_dae.glb' in text
    assert (package / 'meshes' / 'sub' / 'a_stl.glb').is_file()
    assert (package / 'meshes' / 'b_dae.glb').is_file()
    assert not (package / 'robot_collision_glb.urdf').exists()

    assert _run(tool, monkeypatch, 'fake', '--exclude', '*_collision.urdf', '--yes') == 0
    assert not (package / 'robot_glb_glb.urdf').exists()


def test_package_rejects_bad_targets(tool, package, monkeypatch):
    with pytest.raises(SystemExit):
        _run(tool, monkeypatch, 'not_installed')
    (package.parent / 'CMakeLists.txt').write_text('')
    with pytest.raises(SystemExit):
        _run(tool, monkeypatch, 'fake')


@needs_binary
def test_incremental_runs(tool, tmp_path, monkeypatch, capsys):
    (tmp_path / 'a.stl').write_text(STL)
    (tmp_path / 'b.DAE').write_text(DAE.format(axis='Z_UP'))
    urdf = tmp_path / 'r.urdf'
    urdf.write_text(_urdf('a.stl', 'b.DAE'))
    out = tmp_path / 'out'
    monkeypatch.setattr(sys.stdin, 'isatty', lambda: False)

    assert _run(tool, monkeypatch, urdf, '--out', out) == 0
    assert 'converted: 2, unchanged: 0' in capsys.readouterr().out
    assert _run(tool, monkeypatch, urdf, '--out', out) == 0
    assert 'converted: 0, unchanged: 2' in capsys.readouterr().out

    (tmp_path / 'a.stl').write_text(STL.replace('vertex 1 0 0', 'vertex 2 0 0'))
    assert _run(tool, monkeypatch, urdf, '--out', out) == 0
    assert 'converted: 1, unchanged: 1' in capsys.readouterr().out

    urdf.write_text(_urdf('a.stl'))
    assert _run(tool, monkeypatch, urdf, '--out', out) == 0
    assert sorted(p.name for p in out.rglob('*.glb')) == ['a_stl.glb']

    (out / 'r_glb.urdf').unlink()
    (out / '.urdf_to_glb.json').unlink()
    assert _run(tool, monkeypatch, urdf, '--out', out) == 1


CMAKE_PROJECT = '''cmake_minimum_required(VERSION 3.8)
project(demo)
find_package(ament_cmake REQUIRED)
install(DIRECTORY urdf DESTINATION share/${PROJECT_NAME})
ament_index_get_resources(_generators "robot_description_generators")
foreach(_generator IN LISTS _generators)
  find_package(${_generator} REQUIRED)
endforeach()
ament_execute_extensions(robot_description_generators)
ament_package()
'''

PACKAGE_XML = '''<?xml version="1.0"?>
<package format="3">
  <name>demo</name><version>0.0.0</version><description>demo</description>
  <maintainer email="demo@example.com">demo</maintainer><license>Apache-2.0</license>
  <buildtool_depend>ament_cmake</buildtool_depend>
  <export><build_type>ament_cmake</build_type></export>
</package>
'''


@pytest.mark.skipif(
    not os.environ.get('CONVERT_MESHES_TO_GLB_PREFIX'),
    reason='set CONVERT_MESHES_TO_GLB_PREFIX to the install prefix (colcon test does)')
def test_cmake_extension_point(tmp_path):
    source = tmp_path / 'demo'
    urdf = source / 'urdf'
    (urdf / 'meshes').mkdir(parents=True)
    (urdf / 'meshes' / 'a.stl').write_text(STL)
    (urdf / 'meshes' / 'b.dae').write_text(DAE.format(axis='Z_UP'))
    (urdf / 'robot.urdf').write_text(_urdf(
        'package://demo/urdf/meshes/a.stl', 'package://demo/urdf/meshes/b.dae'))
    (urdf / 'robot_collision.urdf').write_text(_urdf('package://demo/urdf/meshes/a.stl'))
    (source / 'CMakeLists.txt').write_text(CMAKE_PROJECT)
    (source / 'package.xml').write_text(PACKAGE_XML)
    build, prefix = tmp_path / 'build', tmp_path / 'install'
    prefixes = [os.environ['CONVERT_MESHES_TO_GLB_PREFIX']]
    prefixes += os.environ.get('CMAKE_PREFIX_PATH', '').split(os.pathsep)
    prefixes += os.environ.get('AMENT_PREFIX_PATH', '').split(os.pathsep)

    env = dict(os.environ)
    env['AMENT_PREFIX_PATH'] = os.pathsep.join(p for p in prefixes if p)

    def build_and_install():
        subprocess.run(
            ['cmake', '--build', str(build)], check=True, capture_output=True, env=env)
        subprocess.run(['cmake', '--install', str(build)], check=True, capture_output=True)

    subprocess.run([
        'cmake', '-S', str(source), '-B', str(build),
        '-DCMAKE_INSTALL_PREFIX=' + str(prefix),
        '-DCMAKE_PREFIX_PATH=' + ';'.join(p for p in prefixes if p),
    ], check=True, capture_output=True, env=env)
    build_and_install()

    share = prefix / 'share' / 'demo' / 'urdf'
    text = (share / 'robot_glb.urdf').read_text()
    assert 'package://demo/urdf/meshes/a_stl.glb' in text
    assert 'package://demo/urdf/meshes/b_dae.glb' in text
    assert (share / 'meshes' / 'a_stl.glb').is_file()
    assert (share / 'meshes' / 'b_dae.glb').is_file()
    assert not (share / 'robot_collision_glb.urdf').exists()
    assert not (share / '.urdf_to_glb.json').exists()
    assert not list(urdf.rglob('*.glb'))

    generated = build / 'convert_meshes_to_glb' / 'urdf' / 'meshes'
    # Age the outputs instead of sleeping: make and cmake --install compare timestamps.
    outputs = [build / 'convert_meshes_to_glb.stamp', *generated.parent.rglob('*'),
               *prefix.rglob('*')]
    for path in outputs:
        if path.is_file():
            stat = path.stat()
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns - 10 ** 10))
    dae_mtime = (generated / 'b_dae.glb').stat().st_mtime_ns
    (urdf / 'meshes' / 'a.stl').write_text(STL.replace('vertex 1 0 0', 'vertex 2 0 0'))
    build_and_install()
    assert (generated / 'b_dae.glb').stat().st_mtime_ns == dae_mtime
    assert (share / 'meshes' / 'a_stl.glb').read_bytes() == \
        (generated / 'a_stl.glb').read_bytes()


@needs_binary
@pytest.mark.parametrize('axis', ['X_UP', 'Y_UP', 'Z_UP'])
def test_dae_keeps_rviz_geometry(tmp_path, axis):
    # RViz ignores <up_axis> but applies <unit>; the GLB must match.
    source = tmp_path / 'm.dae'
    source.write_text(DAE.format(axis=axis).replace('meter="1"', 'meter="0.001"'))
    output = tmp_path / 'm.glb'
    subprocess.run([os.environ['MESH_TO_GLB_BINARY'], str(source), str(output)], check=True)
    document = _document(output)
    position = document['meshes'][0]['primitives'][0]['attributes']['POSITION']
    assert document['accessors'][position]['max'] == pytest.approx([1, 1, 0])
    root = document['nodes'][document['scenes'][0]['nodes'][0]]
    assert root['matrix'] == pytest.approx(
        [0.001, 0, 0, 0, 0, 0.001, 0, 0, 0, 0, 0.001, 0, 0, 0, 0, 1])
