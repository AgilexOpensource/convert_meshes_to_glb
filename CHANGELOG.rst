^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
Changelog for package convert_meshes_to_glb
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

0.2.0 (2026-11-30)
-------------------
* Turn the scripts into a standalone ament_cmake package that works with any URDF.
* ``urdf_to_glb``: convert an installed package next to its URDF files, a package
  source with ``--out``, or any URDF files; ``package://``, ``file://`` and relative
  mesh paths; ``--exclude``, ``--suffix``, ``--package``, ``--package-name``,
  ``--yes`` and ``--jobs``.
* Parallel, incremental conversion: a manifest records content hashes, unchanged
  meshes are skipped and outputs no longer referenced are removed.
* A failed conversion leaves no files or directories behind; existing files not
  written by the tool are only overwritten after confirmation or ``--yes``.
* ``mesh_to_glb`` keeps the geometry RViz shows (COLLADA ``<up_axis>`` ignored, node
  transforms and ``<unit>`` scale kept) and exports ``KHR_materials_unlit``
  materials; STL meshes are light grey.
* CMake function ``convert_meshes_to_glb()`` and an extension for the
  ``robot_description_generators`` extension point, so description packages can
  generate GLB files at build time without naming this package.
* Tests, ament lint, Apache-2.0 license and English/Chinese README.
