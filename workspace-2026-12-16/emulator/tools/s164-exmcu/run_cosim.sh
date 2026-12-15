#!/bin/sh
# S165: real EX MCU (SPI1/SPI4 link) + Z50 QEMU in lockstep. Usage: run_cosim.sh VIRTUAL_SECONDS TAG
VS=${1:-60}; TAG=${2:-s165-cosim}
cd /z/proshivka/emulator/emulator
export PATH="$PATH:/c/msys64/mingw64/bin"   # .toolchain/msys64 junction is empty in this VM
PY=/c/Users/admin/AppData/Local/Programs/Python/Python312/python.exe
R=/z/proshivka/emulator/reports
rm -f $R/$TAG-mcu.log
$PY tools/s164-exmcu/bridge.py --port 47150 --wake-at 200 --log $R/$TAG-mcu.log &
BR=$!
sleep 8
Z50_QEMU_BINARY="$(pwd)/.build/build/qemu-system-arm-s164.exe" $PY tools/s164-exmcu/run_variant.py bridge \
  --firmware ../firmware/extracted/z50-eg-stock.bin --lens-ack --virtual-seconds $VS --sample-virtual 5 \
  --wall-limit 7200 --output $R/boot-health-$TAG.json > $R/boot-health-$TAG.log 2> $R/boot-health-$TAG.log.err
echo "boot_health exit $?"
sleep 2; kill $BR 2>/dev/null
tail -3 $R/$TAG-mcu.log
