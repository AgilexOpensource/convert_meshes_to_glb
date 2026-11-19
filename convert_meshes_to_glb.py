#!/usr/bin/env python3
"""Convert robo_description DAE/STL meshes into GLB files the current viewer can draw.

The viewer is PiperUrdfViewer. JointStateUrdfViewer only inherits it and does not
load meshes itself. That loader:

- drops the root position and quaternion of a loaded mesh
- rotates the whole robot -90 degrees around X
- turns MeshBasicMaterial / MeshLambertMaterial into MeshPhongMaterial

Assimp's glTF exporter writes KHR_materials_pbrSpecularGlossiness. This three.js
build shades that extension almost black under the viewer lights, so a loaded
robot disappears into the dark background. After export, materials are rewritten
to KHR_materials_unlit, keeping the original diffuse color. The viewer then
turns those into the same Phong materials it already uses for DAE meshes.

A DAE becomes <name>_dae.glb. An STL becomes <name>_stl.glb. URDF copies replace
those extensions and are written only under the destination urdf directory.
--src and --dst may be the package directory or the urdf directory.

Usage:
  python3 convert_meshes_to_glb.py --src <源包目录> --dst <目标包目录>
  python3 convert_meshes_to_glb.py --src <源包目录> --dst <目标包目录> --urdf-suffix <后缀>
  python3 convert_meshes_to_glb.py --src <源包目录> --dst <目标包目录> --urdf-suffix <后缀> --ignore-suffix <后缀>
  python3 convert_meshes_to_glb.py --dst <目标包目录> --materials-only
"""

import argparse
import json
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CONVERTER = os.path.join(HERE, "convert_meshes_to_glb")
CONVERTER_SRC = os.path.join(HERE, "convert_meshes_to_glb.cpp")
SPECULAR = "KHR_materials_pbrSpecularGlossiness"
UNLIT = "KHR_materials_unlit"
JSON_CHUNK = 0x4E4F534A


def resolve_urdf_dir(path):
    nested = os.path.join(path, "urdf")
    if os.path.isdir(nested):
        return nested
    if os.path.isdir(path):
        has_urdf = any(
            name.lower().endswith(".urdf") and os.path.isfile(os.path.join(path, name))
            for name in os.listdir(path)
        )
        if has_urdf or os.path.isdir(os.path.join(path, "meshes")):
            return path
    raise ValueError(path + " 不是包目录，也不是 urdf 目录")


def destination_urdf_dir(dst, src, src_urdf):
    if os.path.lexists(dst):
        return resolve_urdf_dir(dst)
    if os.path.abspath(src) == os.path.abspath(src_urdf):
        return dst
    return os.path.join(dst, "urdf")


def mesh_output_name(stem, ext):
    if ext == ".dae":
        return stem + "_dae.glb"
    if ext == ".stl":
        return stem + "_stl.glb"
    return None


def mesh_jobs(src_urdf, dst_urdf):
    src_meshes = os.path.join(src_urdf, "meshes")
    dst_meshes = os.path.join(dst_urdf, "meshes")
    jobs = []
    for dirpath, _, filenames in os.walk(src_meshes):
        relative = os.path.relpath(dirpath, src_meshes)
        for name in sorted(filenames):
            stem, ext = os.path.splitext(name)
            output = mesh_output_name(stem, ext.lower())
            if output is None:
                continue
            destination = os.path.join(dst_meshes, relative, output)
            jobs.append((os.path.join(dirpath, name), destination))
    return jobs


def compile_converter():
    if os.path.exists(CONVERTER) and os.path.getmtime(CONVERTER) >= os.path.getmtime(CONVERTER_SRC):
        return
    subprocess.check_call(
        ["g++", "-O2", "-o", CONVERTER, CONVERTER_SRC, "-lassimp"],
        cwd=HERE,
    )


def convert_geometry(jobs):
    compile_converter()
    for _, destination in jobs:
        os.makedirs(os.path.dirname(destination), exist_ok=True)
    jobs_path = os.path.join(HERE, "convert_meshes_to_glb.jobs")
    with open(jobs_path, "w", encoding="utf-8") as handle:
        for source, destination in jobs:
            handle.write(source + "\n" + destination + "\n")
    subprocess.check_call([CONVERTER, jobs_path], cwd=HERE)


def read_glb(path):
    data = open(path, "rb").read()
    if data[:4] != b"glTF":
        raise ValueError("not a glb: " + path)
    offset = 12
    document = None
    binary = b""
    while offset + 8 <= len(data):
        chunk_length, chunk_type = struct.unpack_from("<II", data, offset)
        chunk = data[offset + 8:offset + 8 + chunk_length]
        offset += 8 + chunk_length
        if chunk_type == JSON_CHUNK:
            document = json.loads(chunk.decode("utf-8").rstrip(" \x00"))
        else:
            binary = chunk
    if document is None:
        raise ValueError("glb has no json chunk: " + path)
    return document, binary


def write_glb(path, document, binary):
    raw = json.dumps(document, separators=(",", ":")).encode("utf-8")
    raw += b" " * ((4 - len(raw) % 4) % 4)
    if len(binary) % 4:
        binary += b"\x00" * (4 - len(binary) % 4)
    body = struct.pack("<II", len(raw), JSON_CHUNK) + raw
    if binary:
        body += struct.pack("<II", len(binary), 0x004E4942) + binary
    blob = b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body
    with open(path, "wb") as handle:
        handle.write(blob)


def rewrite_materials(path):
    document, binary = read_glb(path)
    used = [name for name in document.get("extensionsUsed") or [] if name != SPECULAR]
    if UNLIT not in used:
        used.append(UNLIT)
    document["extensionsUsed"] = used
    required = [name for name in document.get("extensionsRequired") or [] if name != SPECULAR]
    if required:
        document["extensionsRequired"] = required
    else:
        document.pop("extensionsRequired", None)

    for material in document.get("materials") or []:
        extensions = material.get("extensions") or {}
        extensions.pop(SPECULAR, None)
        extensions[UNLIT] = {}
        material["extensions"] = extensions
        pbr = material.setdefault("pbrMetallicRoughness", {})
        pbr.setdefault("baseColorFactor", [0.8, 0.8, 0.8, 1.0])
    write_glb(path, document, binary)


def glb_mesh_path(path):
    lower = path.lower()
    if lower.endswith(".dae"):
        return path[:-4] + "_dae.glb"
    if lower.endswith(".stl"):
        return path[:-4] + "_stl.glb"
    return path


def rewrite_urdf(source, destination):
    text = open(source, encoding="utf-8").read()

    def replace_path(match):
        quoted = match.group(1)
        path = match.group(2)
        return "filename=" + quoted + glb_mesh_path(path) + quoted

    rewritten = re.sub(r'filename=(["\'])([^"\']+)\1', replace_path, text)
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    with open(destination, "w", encoding="utf-8") as handle:
        handle.write(rewritten)


def suffix_has_path(value):
    return bool(value) and ("/" in value or "\\" in value or value in (".", ".."))


def urdf_output_name(name, suffix):
    if not suffix:
        return name
    if suffix_has_path(suffix):
        raise ValueError("urdf suffix must not contain a path: " + suffix)
    stem, ext = os.path.splitext(name)
    return stem + suffix + ext


def urdf_ignored(name, ignore_suffix):
    if not ignore_suffix:
        return False
    stem, _ext = os.path.splitext(name)
    return stem.endswith(ignore_suffix)


def urdf_jobs(src_urdf, dst_urdf, urdf_suffix="", ignore_suffix=""):
    if not os.path.isdir(src_urdf):
        return []
    jobs = []
    for name in sorted(os.listdir(src_urdf)):
        if not name.lower().endswith(".urdf") or urdf_ignored(name, ignore_suffix):
            continue
        jobs.append((
            os.path.join(src_urdf, name),
            os.path.join(dst_urdf, urdf_output_name(name, urdf_suffix)),
        ))
    return jobs


def confirm_overwrites(paths):
    if not paths:
        return True
    if not sys.stdin.isatty():
        print("需要在终端里确认覆盖", file=sys.stderr)
        return False
    print("将覆盖:")
    for path in paths:
        print(path)
    answer = input("覆盖以上文件？[y/n] ").strip().lower()
    if answer != "y":
        print("已取消")
        return False
    return True


def report_write(path, existed):
    kind = "覆盖" if path in existed else "新增"
    print(kind + " " + path)


def existing_glbs(dst_root):
    found = []
    for dirpath, _, filenames in os.walk(dst_root):
        for name in filenames:
            if name.lower().endswith(".glb"):
                found.append(os.path.join(dirpath, name))
    return found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", help="package directory or its urdf directory")
    parser.add_argument("--dst", required=True, help="package directory or its urdf directory")
    parser.add_argument(
        "--urdf-suffix",
        default="",
        help="text inserted before .urdf on exported URDF files; omit to keep the source name",
    )
    parser.add_argument(
        "--ignore-suffix",
        default="",
        help="skip URDF sources whose stem already ends with this text",
    )
    parser.add_argument(
        "--materials-only",
        action="store_true",
        help="rewrite materials of GLB files already in the destination",
    )
    args = parser.parse_args()
    if not args.materials_only and not args.src:
        parser.error("the following arguments are required: --src")
    if args.materials_only and args.urdf_suffix:
        parser.error("--urdf-suffix does not apply with --materials-only")
    if args.materials_only and args.ignore_suffix:
        parser.error("--ignore-suffix does not apply with --materials-only")
    if suffix_has_path(args.urdf_suffix):
        parser.error("--urdf-suffix must not contain a path")
    if suffix_has_path(args.ignore_suffix):
        parser.error("--ignore-suffix must not contain a path")

    try:
        if args.materials_only:
            dst_urdf = resolve_urdf_dir(args.dst)
            src_urdf = None
        else:
            src_urdf = resolve_urdf_dir(args.src)
            dst_urdf = destination_urdf_dir(args.dst, args.src, src_urdf)
    except ValueError as exc:
        parser.error(str(exc))

    if args.materials_only:
        paths = existing_glbs(dst_urdf)
        existed = set(paths)
        if not confirm_overwrites(paths):
            return 1
        for path in paths:
            rewrite_materials(path)
            report_write(path, existed)
    else:
        jobs = mesh_jobs(src_urdf, dst_urdf)
        if not jobs:
            print("no dae/stl meshes under", src_urdf, file=sys.stderr)
            return 1
        urdfs = urdf_jobs(src_urdf, dst_urdf, args.urdf_suffix, args.ignore_suffix)
        mesh_destinations = [destination for _, destination in jobs]
        urdf_destinations = [destination for _, destination in urdfs]
        outputs = mesh_destinations + urdf_destinations
        existed = {path for path in outputs if os.path.exists(path)}
        overwrites = []
        seen = set()
        for path in outputs:
            if path in existed and path not in seen:
                seen.add(path)
                overwrites.append(path)
        if not confirm_overwrites(overwrites):
            return 1
        convert_geometry(jobs)
        for source, destination in urdfs:
            rewrite_urdf(source, destination)
            report_write(destination, existed)
        for path in mesh_destinations:
            rewrite_materials(path)
            report_write(path, existed)
        paths = mesh_destinations

    print("materials rewritten:", len(paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
