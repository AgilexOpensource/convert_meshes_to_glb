// Copyright 2026 Agilex Robotics
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

// Convert one DAE/STL mesh to GLB with the geometry RViz shows for it.
//
// RViz loads meshes with Assimp and ignores the COLLADA <up_axis>, so URDF meshes
// are authored in the link frame whatever up_axis says. The same import setting is
// used here. Node transforms, including the <unit> scale on the root, are kept and
// exported as glTF nodes, which three.js applies like RViz does.
//
// Materials are exported as KHR_materials_unlit with the diffuse color as base
// color. Assimp would otherwise write KHR_materials_pbrSpecularGlossiness,
// which the viewer's three.js build shades almost black. STL files carry no
// material, so they get a light grey.

#include <algorithm>
#include <cctype>
#include <iostream>
#include <string>

#include "assimp/Exporter.hpp"
#include "assimp/Importer.hpp"
#include "assimp/config.h"
#include "assimp/material.h"
#include "assimp/postprocess.h"
#include "assimp/scene.h"

static bool isDae(std::string path)
{
  std::transform(
    path.begin(), path.end(), path.begin(),
    [](unsigned char c) {return static_cast<char>(std::tolower(c));});
  const std::string tail(".dae");
  return path.size() >= tail.size() &&
         path.compare(path.size() - tail.size(), tail.size(), tail) == 0;
}

static void makeUnlit(aiMaterial * material, bool keepColor)
{
  if (!keepColor) {
    const aiColor4D grey(0.8f, 0.8f, 0.8f, 1.0f);
    material->AddProperty(&grey, 1, AI_MATKEY_COLOR_DIFFUSE);
  }
  // The glTF exporter reads the shading model as a raw buffer.
  const aiShadingMode unlit = aiShadingMode_Unlit;
  material->AddBinaryProperty(&unlit, sizeof(unlit), AI_MATKEY_SHADING_MODEL, aiPTI_Buffer);
  // Any of these makes the exporter add KHR_materials_pbrSpecularGlossiness.
  material->RemoveProperty(AI_MATKEY_COLOR_SPECULAR);
  material->RemoveProperty(AI_MATKEY_SHININESS);
  material->RemoveProperty(AI_MATKEY_GLOSSINESS_FACTOR);
}

int main(int argc, char ** argv)
{
  if (argc != 3) {
    std::cerr << "usage: mesh_to_glb <input.dae|input.stl> <output.glb>\n";
    return 2;
  }
  const std::string src = argv[1];
  const std::string dst = argv[2];

  Assimp::Importer importer;
  importer.SetPropertyBool(AI_CONFIG_IMPORT_COLLADA_IGNORE_UP_DIRECTION, true);
  const aiScene * imported = importer.ReadFile(src, aiProcess_Triangulate);
  if (!imported || !imported->mRootNode) {
    std::cerr << "FAIL import " << src << " : " << importer.GetErrorString() << "\n";
    return 1;
  }
  aiScene * scene = const_cast<aiScene *>(imported);
  const bool dae = isDae(src);
  for (unsigned int i = 0; i < scene->mNumMaterials; ++i) {
    makeUnlit(scene->mMaterials[i], dae);
  }

  Assimp::Exporter exporter;
  if (exporter.Export(scene, "glb2", dst) != AI_SUCCESS) {
    std::cerr << "FAIL export " << src << " : " << exporter.GetErrorString() << "\n";
    return 1;
  }
  return 0;
}
