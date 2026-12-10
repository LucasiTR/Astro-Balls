"""pygame 2.6.1 recipe for python-for-android.

Upstream p4a still ships pygame 2.1.0 and marks that recipe broken against
current SDL2. pygame-ce has no merged recipe (p4a PR 2971 is still open), so
the Android build uses pygame 2.6.1, the same release pinned in pyproject.toml.

The GitHub archive has no pregenerated C, so Cython rebuilds the extensions
against the Android Python. Two fixes from a 2026 p4a build of this version:

- Drop the optional ``_sprite`` accelerator. ``pygame.sprite`` does not import
  it, and Cython 3.1 rejects ``src_c/cython/pygame/_sprite.pyx``.
- Compile the SSE2/AVX2 blitters into ``surface``. The Android setup template
  omits them, and ``surface.so`` then fails to load on the device.
"""

import os
from os.path import join

from pythonforandroid.recipes.pygame import Pygame2Recipe


class Pygame261Recipe(Pygame2Recipe):
    version = "2.6.1"
    url = "https://github.com/pygame/pygame/archive/{version}.tar.gz"
    hostpython_prerequisites = ["setuptools", "cython>=3.1"]

    def prebuild_arch(self, arch):
        super().prebuild_arch(arch)
        build_dir = self.get_build_dir(arch.arch)
        setup_path = join(build_dir, "Setup")
        with open(setup_path, encoding="utf-8") as handle:
            lines = handle.readlines()

        patched = []
        for line in lines:
            stripped = line.lstrip()
            if stripped.startswith("_sprite "):
                patched.append("# optional accelerator skipped; pygame.sprite is pure Python\n")
                continue
            needle = "surface src_c/surface.c "
            replacement = (
                "surface src_c/simd_blitters_sse2.c src_c/simd_blitters_avx2.c src_c/surface.c "
            )
            if stripped.startswith("surface ") and "simd_blitters_sse2.c" not in line and needle in line:
                line = line.replace(needle, replacement, 1)
            patched.append(line)

        with open(setup_path, "w", encoding="utf-8") as handle:
            handle.writelines(patched)

        sprite_pyx = join(build_dir, "src_c", "cython", "pygame", "_sprite.pyx")
        if os.path.exists(sprite_pyx):
            os.remove(sprite_pyx)


recipe = Pygame261Recipe()
