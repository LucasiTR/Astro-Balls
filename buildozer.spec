# Starter spec for Buildozer. Finish the package name, domain, icon, and
# signing on your machine. The file Buildozer reads is buildozer.spec.
#
# Desktop and Android both use pygame 2.6.1 (import name: pygame). That is the
# release in pyproject.toml, and it is the release this spec can compile.
# python-for-android's stock pygame recipe is pinned to 2.1.0 and is marked
# broken against current SDL2. pygame-ce is the maintained desktop fork and
# would also import as pygame, but p4a has no merged pygame-ce recipe.
# p4a-recipes/pygame overrides the stock recipe with 2.6.1.

[app]
title = Astro-Balls
package.name = astroballs
package.domain = org.astroballs
source.dir = .
source.include_exts = py,wav,ttf,json,png,jpg,ogg
source.exclude_dirs = tests,bin,.git,.venv,__pycache__,.buildozer,p4a-recipes
source.exclude_patterns = delta-install.sh,game_state.jsonl,game_events.jsonl,*Zone.Identifier
version = 0.2.0
requirements = python3,pygame
orientation = landscape
fullscreen = 1
# sdl2 is the bootstrap that launches main.py for pygame 2. Do not switch this
# to the old pygame bootstrap.
p4a.bootstrap = sdl2
p4a.local_recipes = ./p4a-recipes

# One architecture keeps the first debug build smaller. Add armeabi-v7a if
# you still ship 32-bit phones.
android.archs = arm64-v8a
android.ndk = 28c
android.api = 34
android.minapi = 24
android.accept_sdk_license = True

# Buildozer 1.6 asks sdkmanager for the newest build-tools package and
# strips the hyphen, so 38.0.0-rc1 becomes build-tools;38.0.0rc1 and the
# install fails with "Aidl not found". Skip pre-release build-tools, or
# install a stable one yourself: sdkmanager "build-tools;35.0.0"
#
# Install libssl-dev before the first build. The host Python that
# python-for-android compiles on the PC has no ssl module without it, and
# the pygame recipe then cannot pip-install Cython.

[buildozer]
log_level = 2
warn_on_root = 1
