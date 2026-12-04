#!/bin/sh
# Build the IEDs on Linux and use them on the virtual station network.
#   sh microgrid/ied/netlab.sh test                 IED tests over Layer 2 GOOSE; saves build/captures/microgrid-goose.pcap
#   sh microgrid/ied/netlab.sh serve [extra args]    lab and HMI at http://127.0.0.1:8095/ until Ctrl+C
#                                                     e.g. --flat or --iec104-policy accept|disabled
#   sh microgrid/ied/netlab.sh record                build/captures/microgrid-station.pcap and microgrid-supervisory.pcap
# Needs: g++, cmake, python3, ip, tcpdump. Root is used only for the network and what runs on it.
set -eu
action=${1:-test}
case "$action" in test|serve|record) ;; *) echo "Usage: $0 test|serve|record [extra args]" >&2; exit 2 ;; esac
[ $# -gt 0 ] && shift || true
root=$(cd "$(dirname "$0")/../.." && pwd)
build=${MG_BUILD_DIR:-$HOME/.cache/microgrid-ied}
for tool in g++ cmake python3 ip tcpdump; do
    command -v "$tool" >/dev/null || { echo "Missing $tool: sudo apt install build-essential cmake tcpdump" >&2; exit 1; }
done
cmake -S "$root/microgrid/ied" -B "$build" -DCMAKE_BUILD_TYPE=Release >/dev/null
cmake --build "$build" --target mg-all -j"$(nproc)" | grep -E "error|Built target mg" || true
test -x "$build/bin/mg-ied"

as_root=
[ "$(id -u)" = 0 ] || as_root=sudo
cd "$root"
if [ "$action" != test ]; then
    exec $as_root env MG_IED_BIN="$build/bin" PYTHONDONTWRITEBYTECODE=1 python3 -m microgrid.netlab "$action" "$@"
fi
captures=${MG_CAPTURE_DIR:-$root/build/captures}
mkdir -p "$captures"
$as_root env MG_IED_BIN="$build/bin" PYTHONDONTWRITEBYTECODE=1 sh -s -- "$captures" <<'ROOT'
set -eu
capture=
cleanup() {
    [ -z "$capture" ] || { kill "$capture" 2>/dev/null || true; wait "$capture" 2>/dev/null || true; capture=; }
    python3 -m microgrid.netlab down
}
trap cleanup EXIT INT TERM
python3 -m microgrid.netlab up
tcpdump -i mgbr-sta -U -Z root -w "$1/microgrid-goose.pcap" 2>/dev/null &
capture=$!
MG_NETNS=1 MG_CAPTURE_IFACE=mgbr-sta python3 -m unittest -v microgrid.tests.test_ieds
ROOT
