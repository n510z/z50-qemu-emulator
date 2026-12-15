#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")/.build"
python3 ../prepare_z50.py
mkdir -p build
cd build
if [ ! -f build.ninja ]; then
  ../qemu-10.2.4/configure --target-list=arm-softmmu --without-default-devices --without-default-features --enable-tcg --enable-fdt=internal --disable-docs --disable-tools --disable-user --disable-werror --disable-gtk --disable-sdl --disable-vnc --disable-opengl --disable-guest-agent --disable-slirp --disable-rust --disable-debug-info --python=/mingw64/bin/python3
fi
python3 ../../build_evidence.py --snapshot
ninja -j4 qemu-system-arm.exe
# The minimal QEMU configuration has no display-codec dependencies.
# Recompile just the board and statically link the WI thumbnail encoder.
if [ -f /mingw64/lib/libjpeg.a ]; then
  exec /mingw64/bin/python3 ../../rebuild_fast.py
fi
./qemu-system-arm.exe --version
python3 ../../build_evidence.py
