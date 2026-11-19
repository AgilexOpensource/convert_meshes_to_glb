// Convert DAE/STL meshes to GLB without changing vertex coordinates.
//
// URDFLoader drops the root position and quaternion of a loaded mesh, and the
// viewer then rotates the whole robot by -90 degrees around X. ColladaLoader
// puts a Z-up correction on that root, so it is discarded. The GLB must keep
// the original Z-up vertices and an identity root, or the mesh will not line
// up with the URDF joints.

#include <assimp/Exporter.hpp>
#include <assimp/Importer.hpp>
#include <assimp/postprocess.h>
#include <assimp/scene.h>

#include <cmath>
#include <fstream>
#include <iostream>
#include <string>

static bool nearMatrix(const aiMatrix4x4& m, const float expected[16]) {
    const float actual[16] = {
        m.a1, m.a2, m.a3, m.a4,
        m.b1, m.b2, m.b3, m.b4,
        m.c1, m.c2, m.c3, m.c4,
        m.d1, m.d2, m.d3, m.d4};
    for (int i = 0; i < 16; ++i) {
        if (std::fabs(actual[i] - expected[i]) > 1e-4f) return false;
    }
    return true;
}

static bool nearZUp(const aiMatrix4x4& m) {
    const float expected[16] = {
        1, 0, 0, 0,
        0, 0, 1, 0,
        0, -1, 0, 0,
        0, 0, 0, 1};
    return nearMatrix(m, expected);
}

static bool nearIdentity(const aiMatrix4x4& m) {
    const float expected[16] = {
        1, 0, 0, 0,
        0, 1, 0, 0,
        0, 0, 1, 0,
        0, 0, 0, 1};
    return nearMatrix(m, expected);
}

static bool endsWith(const std::string& value, const char* suffix) {
    const std::string tail(suffix);
    return value.size() >= tail.size() && value.compare(value.size() - tail.size(), tail.size(), tail) == 0;
}

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: convert_meshes_to_glb jobs.txt\n";
        return 2;
    }
    std::ifstream in(argv[1]);
    if (!in) {
        std::cerr << "cannot open " << argv[1] << "\n";
        return 2;
    }

    std::string src, dst;
    int index = 0, ok = 0, fail = 0;
    while (std::getline(in, src)) {
        if (!std::getline(in, dst)) {
            std::cerr << "jobs file truncated\n";
            return 2;
        }
        if (src.empty() || dst.empty()) continue;
        ++index;

        Assimp::Importer importer;
        const aiScene* scene = importer.ReadFile(src, aiProcess_Triangulate);
        if (!scene || !scene->mRootNode) {
            std::cerr << "FAIL import " << src << " : " << importer.GetErrorString() << "\n";
            ++fail;
            continue;
        }

        aiScene* mutableScene = const_cast<aiScene*>(scene);
        const aiMatrix4x4& root = mutableScene->mRootNode->mTransformation;
        if (endsWith(src, ".dae")) {
            if (!nearZUp(root)) {
                std::cerr << "FAIL unexpected dae root " << src << "\n";
                ++fail;
                continue;
            }
            mutableScene->mRootNode->mTransformation = aiMatrix4x4();
        } else if (!nearIdentity(root)) {
            std::cerr << "FAIL unexpected stl root " << src << "\n";
            ++fail;
            continue;
        }

        Assimp::Exporter exporter;
        if (exporter.Export(scene, "glb2", dst) != AI_SUCCESS) {
            std::cerr << "FAIL export " << src << " : " << exporter.GetErrorString() << "\n";
            ++fail;
            continue;
        }
        ++ok;
        std::cout << ok << " " << dst << "\n" << std::flush;
    }

    std::cout << "done ok=" << ok << " fail=" << fail << " total=" << index << "\n";
    return fail ? 1 : 0;
}
