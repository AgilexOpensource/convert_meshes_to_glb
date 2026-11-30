#!/usr/bin/env python3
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

"""
Convert the DAE/STL meshes referenced by URDF files into a self-contained GLB bundle.

The output directory holds the rewritten URDF files and a meshes/ tree, so it can be
served to a web viewer as is, without the source packages or a ROS installation.
Each mesh is converted by mesh_to_glb (Assimp), which also turns materials into
KHR_materials_unlit; see src/mesh_to_glb.cpp for why.

A DAE becomes <name>_dae.glb and an STL becomes <name>_stl.glb. Other mesh files are
copied unchanged. A mesh from package://<pkg>/<path> is written to
meshes/<pkg>/<path> (for the converted package, its path relative to urdf/); a mesh
given by file:// or a file path is written to meshes/_file/<absolute path>.

Usage:
  urdf_to_glb <package> [--out <dir>] [--exclude <pattern>]... [--suffix <text>]
              [--package <name>=<dir>]... [--yes] [--jobs <n>]
  urdf_to_glb <urdf>... --out <dir> [--suffix <text>] [--package <name>=<dir>]...
              [--package-name <name>] [--yes] [--jobs <n>]

With a package name, every <share>/urdf/*.urdf of the installed package is converted
next to the original in <share>/urdf/: A.urdf becomes A_glb.urdf and
package://<package>/urdf/meshes/a.dae becomes package://<package>/urdf/meshes/a_dae.glb.
The source tree is not touched, and ROS tools find the result without a rebuild.
--out writes the same layout elsewhere; the convert_meshes_to_glb() CMake function
uses it to generate the files in the build tree of the package.

Runs are incremental: <out>/.urdf_to_glb.json records each output and the hash of its
source. Unchanged meshes are skipped, and outputs of an earlier run that are no longer
referenced are deleted. Files not recorded there are only overwritten after a prompt.
"""

from concurrent.futures import ThreadPoolExecutor
import argparse
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import unquote, urlparse

MANIFEST = ".urdf_to_glb.json"
MESH_FILENAME = re.compile(r'(<mesh\b[^>]*?\bfilename\s*=\s*)(["\'])([^"\']+)\2')


def mesh_to_glb_binary():
    """Return the mesh_to_glb program installed next to this script."""
    binary = os.environ.get("MESH_TO_GLB_BINARY") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "mesh_to_glb")
    if not os.access(binary, os.X_OK):
        raise RuntimeError("mesh_to_glb not found: " + binary)
    return binary


def share_directory(name):
    """Return the installed share directory of a package, or None."""
    from ament_index_python.packages import get_package_share_directory, \
        PackageNotFoundError
    try:
        return get_package_share_directory(name)
    except PackageNotFoundError:
        return None


def package_resolver(overrides):
    """Return a function mapping a package name to its directory."""
    def resolve(name):
        path = overrides.get(name) or share_directory(name)
        if not path:
            raise ValueError(
                "cannot find package " + name + "; pass --package " + name + "=<dir>")
        return path
    return resolve


def resolve_mesh(uri, urdf_dir, resolve_package, home=""):
    """
    Return (absolute source path, output path relative to the output directory).

    Meshes under the urdf/ directory of the home package keep their path relative to
    urdf/, so the output directory mirrors urdf/. Other package meshes go to
    meshes/<package>/, other files to meshes/_file/.
    """
    if uri.startswith("package://"):
        rest = uri[len("package://"):]
        name, _, relative = rest.partition("/")
        if not name or not relative:
            raise ValueError("bad package uri: " + uri)
        source = os.path.join(resolve_package(name), relative)
        relative = os.path.normpath(relative)
        if relative.split(os.sep)[0] == os.pardir or os.path.isabs(relative):
            raise ValueError("package uri leaves its package: " + uri)
        if name == home and relative.startswith("urdf" + os.sep):
            output = relative[len("urdf" + os.sep):]
        else:
            output = os.path.join("meshes", name, relative)
    else:
        if uri.startswith("file://"):
            path = unquote(urlparse(uri).path)
        elif "://" in uri:
            raise ValueError("unsupported mesh uri: " + uri)
        else:
            path = uri if os.path.isabs(uri) else os.path.join(urdf_dir, uri)
        source = os.path.abspath(path)
        output = os.path.join("meshes", "_file", source.lstrip(os.sep))
    if not os.path.isfile(source):
        raise ValueError("mesh not found: " + uri + " -> " + source)
    return source, glb_mesh_path(output)


def glb_mesh_path(path):
    lower = path.lower()
    if lower.endswith(".dae"):
        return path[:-4] + "_dae.glb"
    if lower.endswith(".stl"):
        return path[:-4] + "_stl.glb"
    return path


def mesh_reference(output, base):
    return base + output.replace(os.sep, "/")


def plan(urdfs, out, suffix, resolve_package, base, home=""):
    """Return URDF texts to write and mesh jobs {destination: source}."""
    documents = {}
    meshes = {}
    for urdf in urdfs:
        urdf = os.path.abspath(urdf)
        text = open(urdf, encoding="utf-8").read()
        urdf_dir = os.path.dirname(urdf)

        def replace(match):
            source, output = resolve_mesh(match.group(3), urdf_dir, resolve_package, home)
            destination = os.path.join(out, output)
            if meshes.setdefault(destination, source) != source:
                raise ValueError("two meshes map to " + destination)
            quote = match.group(2)
            return match.group(1) + quote + mesh_reference(output, base) + quote

        stem, ext = os.path.splitext(os.path.basename(urdf))
        destination = os.path.join(out, stem + suffix + ext)
        if destination in documents:
            raise ValueError("two URDF files map to " + destination)
        documents[destination] = MESH_FILENAME.sub(replace, text)
    return documents, meshes


def confirm_overwrites(paths, assume_yes):
    if not paths or assume_yes:
        return True
    if not sys.stdin.isatty():
        print("output files exist; rerun in a terminal or pass --yes", file=sys.stderr)
        return False
    print("These files exist and will be overwritten:")
    for path in paths:
        print("  " + path)
    if input("Overwrite? [y/N] ").strip().lower() != "y":
        print("Cancelled")
        return False
    return True


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_manifest(out):
    """Return the manifest of an earlier run in out, or an empty one."""
    try:
        with open(os.path.join(out, MANIFEST), encoding="utf-8") as handle:
            manifest = json.load(handle)
        if isinstance(manifest.get("outputs"), dict):
            return manifest
    except (OSError, ValueError):
        pass
    return {"converter": "", "outputs": {}}


def write_manifest(out, converter, outputs):
    path = os.path.join(out, MANIFEST)
    with open(path + ".tmp", "w", encoding="utf-8") as handle:
        json.dump({"converter": converter, "outputs": outputs}, handle, indent=1, sort_keys=True)
    os.replace(path + ".tmp", path)


def remove_stale(out, paths):
    """Delete files of an earlier run and the directories they leave empty."""
    for path in sorted(paths):
        if os.path.isfile(path) or os.path.islink(path):
            os.remove(path)
            print("removed " + path)
        parent = os.path.dirname(path)
        while parent != out and os.path.isdir(parent) and not os.listdir(parent):
            os.rmdir(parent)
            parent = os.path.dirname(parent)


def make_directories(paths):
    """Create the parent directories of paths; return the ones created, deepest first."""
    created = []
    for path in paths:
        parent = os.path.dirname(path)
        missing = []
        while parent and not os.path.isdir(parent):
            missing.append(parent)
            parent = os.path.dirname(parent)
        for directory in reversed(missing):
            os.mkdir(directory)
            created.append(directory)
    return sorted(created, key=len, reverse=True)


def remove_empty(directories):
    for directory in directories:
        if os.path.isdir(directory) and not os.listdir(directory):
            os.rmdir(directory)


def convert_meshes(jobs, workers):
    """
    Convert {destination: source} meshes in parallel; return True on success.

    Each GLB is written to <destination>.tmp first and renamed only when every mesh
    converted, so a failure leaves existing outputs untouched and adds no new files.
    """
    if not jobs:
        return True
    binary = mesh_to_glb_binary()

    def convert(destination):
        result = subprocess.run(
            [binary, jobs[destination], destination + ".tmp"],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if result.returncode:
            sys.stderr.write(result.stderr or "FAIL " + jobs[destination] + "\n")
        return result.returncode == 0

    # Largest meshes first, so the slowest ones do not start last.
    order = sorted(jobs, key=lambda d: os.path.getsize(jobs[d]), reverse=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        ok = all(list(pool.map(convert, order)))
    for destination in order:
        if ok:
            os.replace(destination + ".tmp", destination)
        elif os.path.exists(destination + ".tmp"):
            os.remove(destination + ".tmp")
    return ok


def parse_packages(values, parser):
    packages = {}
    for value in values:
        name, sep, path = value.partition("=")
        if not sep or not name or not path:
            parser.error("--package expects <name>=<dir>: " + value)
        if not os.path.isdir(path):
            parser.error("--package directory does not exist: " + path)
        packages[name] = os.path.abspath(path)
    return packages


def package_urdfs(root, excludes, suffix, parser):
    """Return the <root>/urdf/*.urdf files to convert; skips earlier outputs."""
    urdf_dir = os.path.join(root, "urdf")
    urdfs = sorted(
        os.path.join(urdf_dir, entry) for entry in os.listdir(urdf_dir)
        if entry.endswith(".urdf") and not entry.endswith(suffix + ".urdf")
        and not any(fnmatch.fnmatch(entry, p) for p in excludes)
    ) if os.path.isdir(urdf_dir) else []
    if not urdfs:
        parser.error("no URDF files to convert in " + urdf_dir)
    return urdfs


def parse_args():
    parser = argparse.ArgumentParser(
        description="Convert the meshes of URDF files into a self-contained GLB bundle.")
    parser.add_argument(
        "target", nargs="+",
        help="a package name, or URDF files to convert (run xacro first)")
    parser.add_argument(
        "--out",
        help="output directory; defaults to <share>/urdf of the package, "
        "required for URDF files")
    parser.add_argument(
        "--exclude", action="append", default=[], metavar="PATTERN",
        help="skip package URDF files matching this glob, e.g. '*_collision.urdf'")
    parser.add_argument(
        "--suffix", default="_glb", help="text inserted before .urdf in output names")
    parser.add_argument(
        "--package", action="append", default=[], metavar="NAME=DIR",
        help="directory of a package used by package:// URIs; overrides the ament index")
    parser.add_argument(
        "--package-name", default="",
        help="for URDF files: write mesh references as package://NAME/meshes/... "
        "instead of relative paths")
    parser.add_argument("--yes", action="store_true", help="overwrite existing output files")
    parser.add_argument(
        "--jobs", type=int, default=os.cpu_count() or 1,
        help="number of meshes converted in parallel (default: CPU count)")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be at least 1")
    if "/" in args.suffix or "\\" in args.suffix:
        parser.error("--suffix must not contain a path")
    return parser, args


def resolve_targets(args, resolve_package, parser):
    """Return (URDF files, output dir, mesh reference prefix, home package, guard dir)."""
    target = args.target[0]
    if len(args.target) == 1 and not target.endswith(".urdf") and not os.path.isfile(target):
        if not args.suffix:
            parser.error("--suffix must not be empty for a package")
        if args.package_name:
            parser.error("--package-name applies only to URDF files")
        try:
            root = resolve_package(target)
        except ValueError:
            parser.error("cannot find package " + target +
                         "; source its install/setup.bash or pass --package")
        urdfs = package_urdfs(root, args.exclude, args.suffix, parser)
        base = "package://" + target + "/urdf/"
        if args.out:
            return urdfs, os.path.abspath(args.out), base, target, ""
        real_root = os.path.realpath(root)
        if any(os.path.exists(os.path.join(real_root, f)) for f in ("CMakeLists.txt", "setup.py")):
            parser.error(root + " is a source directory; pass --out <dir>")
        return urdfs, os.path.join(root, "urdf"), base, target, real_root
    if args.exclude:
        parser.error("--exclude applies only to a package name")
    if not args.out:
        parser.error("--out is required when converting URDF files")
    for urdf in args.target:
        if not os.path.isfile(urdf):
            parser.error("URDF not found: " + urdf)
    base = "package://" + args.package_name + "/" if args.package_name else ""
    return args.target, os.path.abspath(args.out), base, "", ""


def check_outputs(outputs, sources, guard, parser):
    """Refuse to overwrite sources, follow symlinks out of guard, or write without access."""
    sources = {os.path.realpath(path) for path in sources}
    for destination in outputs:
        if os.path.islink(destination) or os.path.realpath(destination) in sources:
            parser.error("output would overwrite a source file: " + destination)
        parent = os.path.dirname(destination)
        while not os.path.exists(parent):
            parent = os.path.dirname(parent)
        real_parent = os.path.realpath(parent)
        if guard and not (real_parent + os.sep).startswith(guard + os.sep):
            parser.error(
                "output would leave the installed package through a symlink: " + destination)
        if not os.access(real_parent, os.W_OK):
            parser.error("cannot write " + destination + "; pass --out <dir>")


def main():
    parser, args = parse_args()
    resolve_package = package_resolver(parse_packages(args.package, parser))
    urdfs, out, base, home, guard = resolve_targets(args, resolve_package, parser)
    try:
        documents, meshes = plan(urdfs, out, args.suffix, resolve_package, base, home)
    except ValueError as exc:
        parser.error(str(exc))
    outputs = sorted(documents) + sorted(meshes)
    check_outputs(outputs, list(meshes.values()) + list(urdfs), guard, parser)

    try:
        converter = sha256(mesh_to_glb_binary())
    except RuntimeError as exc:
        print("error: " + str(exc), file=sys.stderr)
        return 1
    manifest = load_manifest(out)
    owned = {os.path.join(out, rel) for rel in manifest["outputs"]}
    reusable = manifest["outputs"] if manifest["converter"] == converter else {}
    foreign = sorted(p for p in outputs if p not in owned and os.path.lexists(p))
    if not confirm_overwrites(foreign, args.yes):
        return 1

    started = time.monotonic()
    hashes = {d: sha256(s) for d, s in meshes.items()}
    pending = {
        d: s for d, s in meshes.items()
        if not (os.path.isfile(d) and reusable.get(os.path.relpath(d, out)) == hashes[d])}
    created = make_directories(outputs)
    glbs = {d: s for d, s in pending.items() if d.endswith(".glb")}
    try:
        converted = convert_meshes(glbs, args.jobs)
    except (OSError, RuntimeError) as exc:
        remove_empty(created)
        print("error: " + str(exc), file=sys.stderr)
        return 1
    if not converted:
        remove_empty(created)
        print("error: some meshes failed to convert (see FAIL lines above); "
              "nothing was written", file=sys.stderr)
        return 1
    for destination, source in sorted(pending.items()):
        if destination not in glbs:
            shutil.copyfile(source, destination)
    unchanged = len(meshes) - len(pending)
    for destination, text in sorted(documents.items()):
        if not os.path.isfile(destination) or open(destination, encoding="utf-8").read() != text:
            pending[destination] = None
            with open(destination, "w", encoding="utf-8") as handle:
                handle.write(text)
    for path in sorted(pending):
        print("wrote " + path)
    remove_stale(out, owned - set(outputs))
    entries = {os.path.relpath(d, out): hashes.get(d) for d in outputs}
    write_manifest(out, converter, entries)
    print("urdf: %d, meshes: %d, converted: %d, unchanged: %d, %.1f s" % (
        len(documents), len(meshes), len(glbs), unchanged, time.monotonic() - started))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
