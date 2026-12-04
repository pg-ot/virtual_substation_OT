"""Virtual station network on Linux: one network namespace, MAC and IP per device.

    sudo python3 -m microgrid.netlab up [--flat] | down | serve [--port 8095] [--flat]
                                        [--iec104-policy visibility|accept|disabled] | record [--out DIR]

Needs root. It creates only its own bridges, veth pairs and namespaces (all named
mg*), adds no routes to other networks and removes them again.

    station      mgbr-sta  192.168.10.0/24  MMS and GOOSE; supervisor and HMI at .20
    supervisory  mgbr-up   192.168.20.0/24  IEC 104 only; the host has no address here
    field        mgbr-fld  192.168.30.0/24  private field wiring to the plant at .1
    enterprise   —         no address of its own  a network namespace with no process in
                            it, for a red team to probe reachability from. It always has
                            an interface on the supervisory network (it can reach the IEC
                            104 gateway, the one approved path). --flat also wires it onto
                            the station network, as if the station and supervisory
                            networks had never been separated -- for the segmentation
                            challenge, run the same probe with and without --flat:

        sudo ip netns exec mg-enterprise nc -zv 192.168.20.30 2404    # always reaches it
        sudo ip netns exec mg-enterprise nc -zv 192.168.10.13 102     # only reaches it with --flat
"""
import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from .fieldio import BAYS

NETWORKS = {"sta": ("mgbr-sta", "192.168.10", 20), "up": ("mgbr-up", "192.168.20", None),
            "fld": ("mgbr-fld", "192.168.30", 1)}
ADDRESS = {"UTILITY": 11, "MOTOR": 12, "TRANSFORMER": 13, "MICRO_IN": 14, "BESS": 15, "DER": 16, "GENSET": 17,
           "FLEX": 18, "ESSENTIAL": 19, "FACILITIES": 21, "BUSPROT": 22,      # .20 is the supervisor
           "GATEWAY": 30, "CENTRE": 40, "ENTERPRISE": 50}
# device -> interfaces inside its namespace. ENTERPRISE's station-side interface is
# added by up() only when flat=True.
INTERFACES = {**{name: (("eth0", "sta"), ("eth1", "fld")) for name in BAYS},
              "GATEWAY": (("eth0", "sta"), ("eth1", "up")),
              "CENTRE": (("eth0", "up"),),
              "ENTERPRISE": (("eth0", "up"),)}
MMS_PORT, IEC104_PORT = 102, 2404


def namespace(device):
    return "mg-" + device.lower().replace("_", "-")


def ip(device, network):
    return f"{NETWORKS[network][1]}.{ADDRESS[device]}"


def mac(device, network):
    return "02:00:c0:a8:{:02x}:{:02x}".format(int(NETWORKS[network][1].split(".")[2]), ADDRESS[device])


def run(*arguments, check=True):
    result = subprocess.run(arguments, capture_output=True, text=True)
    if check and result.returncode:
        raise OSError(f"{' '.join(arguments)}: {result.stderr.strip()}")
    return result


def require_root():
    if not sys.platform.startswith("linux") or os.geteuid() != 0:
        raise SystemExit("The virtual station network needs Linux and root.")


def down():
    for device in INTERFACES:
        run("ip", "netns", "del", namespace(device), check=False)
    for bridge, _, _ in NETWORKS.values():
        run("ip", "link", "del", bridge, check=False)


def up(flat=False):
    down()
    for bridge, prefix, host in NETWORKS.values():
        run("ip", "link", "add", bridge, "type", "bridge")
        run("ip", "link", "set", bridge, "type", "bridge", "mcast_snooping", "0")
        run("sysctl", "-qw", f"net.ipv6.conf.{bridge}.disable_ipv6=1", check=False)
        if host:
            run("ip", "addr", "add", f"{prefix}.{host}/24", "dev", bridge)
        run("ip", "link", "set", bridge, "up")
    for device, interfaces in INTERFACES.items():
        if device == "ENTERPRISE" and flat:
            interfaces = interfaces + (("eth1", "sta"),)
        space = namespace(device)
        run("ip", "netns", "add", space)
        run("ip", "netns", "exec", space, "sysctl", "-qw", "net.ipv6.conf.default.disable_ipv6=1", check=False)
        run("ip", "-n", space, "link", "set", "lo", "up")
        for inner, network in interfaces:
            bridge = NETWORKS[network][0]
            outer = f"mg{network}{ADDRESS[device]}"
            run("ip", "link", "add", outer, "type", "veth", "peer", "name", inner, "netns", space)
            run("sysctl", "-qw", f"net.ipv6.conf.{outer}.disable_ipv6=1", check=False)
            run("ip", "link", "set", outer, "master", bridge)
            run("ip", "link", "set", outer, "up")
            run("ip", "-n", space, "link", "set", inner, "address", mac(device, network))
            run("ip", "-n", space, "addr", "add", f"{ip(device, network)}/24", "dev", inner)
            run("ip", "-n", space, "link", "set", inner, "up")


class Netns:
    """Wiring for Station: every device in its own namespace, real Layer 2 GOOSE."""
    mode = "GOOSE on the virtual station network"
    field_bind = field_host = "192.168.30.1"

    def check_ports(self, iec104):
        pass

    def prefix(self, device):
        return ["ip", "netns", "exec", namespace(device)]

    def mms(self, name):
        return ip(name, "sta"), MMS_PORT

    def peer_arguments(self):
        return {name: ["--goose", "eth0"] for name in BAYS}, ["--goose", NETWORKS["sta"][0]]

    def iec104(self):
        """(gateway prefix, listen address, control centre prefix, port)."""
        return self.prefix("GATEWAY"), ip("GATEWAY", "up"), self.prefix("CENTRE"), IEC104_PORT


def record(out):
    from .record import capture_files, run_scenario
    out.mkdir(parents=True, exist_ok=True)
    up()
    captures = []
    try:
        for bridge, name in (("mgbr-sta", "microgrid-station.pcap"), ("mgbr-up", "microgrid-supervisory.pcap")):
            captures.append(subprocess.Popen(["tcpdump", "-i", bridge, "-U", "-Z", "root", "-w", str(out / name)],
                                             stderr=subprocess.DEVNULL))
        time.sleep(1.5)
        run_scenario(wiring=Netns())
    finally:
        time.sleep(1)
        for process in captures:
            process.terminate()
            process.wait(10)
        down()
    capture_files(out, ("microgrid-station.pcap", "microgrid-supervisory.pcap"))


def main():
    parser = argparse.ArgumentParser(description="Virtual station network for the microgrid lab")
    parser.add_argument("action", choices=("up", "down", "serve", "record"))
    parser.add_argument("--port", type=int, default=8095)
    parser.add_argument("--out", type=Path, default=Path("build/captures"))
    parser.add_argument("--flat", action="store_true",
                        help="up/serve: also wire ENTERPRISE onto the station network, as if unsegmented")
    parser.add_argument("--iec104-policy", choices=("visibility", "accept", "disabled"), default="visibility",
                        help="serve: remote command policy for the segmentation/authority challenges")
    parser.add_argument("--modbus", action="store_true",
                        help="serve: also serve BESS, DER and GENSET as Modbus TCP, on the station network")
    args = parser.parse_args()
    require_root()
    sys.dont_write_bytecode = True
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    if args.action == "up":
        up(flat=args.flat)
    elif args.action == "down":
        down()
    elif args.action == "record":
        record(args.out)
    else:
        from .server import main as serve
        up(flat=args.flat)
        arguments = ["--ieds", "netns", "--iec104", "--iec104-policy", args.iec104_policy, "--port", str(args.port)]
        if args.modbus:
            arguments += ["--modbus", "--modbus-host", f"{NETWORKS['sta'][1]}.{NETWORKS['sta'][2]}"]
        try:
            serve(arguments)
        finally:
            down()


if __name__ == "__main__":
    main()
