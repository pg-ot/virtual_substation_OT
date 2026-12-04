"""Record participant-style MMS and IEC 104 captures of the running microgrid.

    python -m microgrid.record [--tshark PATH] [--out build/captures]

Starts its own lab, IEDs, IEC 104 gateway and control centre on the bench peer
link, runs a switching scenario with a utility outage and writes microgrid-mms.pcap
(TCP 102) and microgrid-iec104.pcap (TCP 2404). Stop a running lab server first.
For captures with real addresses and GOOSE use: sh microgrid/ied/netlab.sh record
"""
import argparse
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .server import Service
from .station import IEC104_HOST, IEC104_PORT, MMS_HOSTS, MMS_PORT


def start_capture(tshark, name, capture_filter):
    interface = r"\Device\NPF_Loopback" if os.name == "nt" else "lo"
    process = subprocess.Popen([tshark, "-i", interface, "-f", capture_filter, "-F", "pcap", "-w", str(name)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    if process.poll() is not None:
        raise SystemExit("tshark could not capture on the loopback interface")
    return process


def wait(service, condition, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        with service.lock:
            if condition():
                return
        time.sleep(0.05)
    raise SystemExit(f"Scenario timed out: {service.lab.supervisor.reason}")


def scenario(service):
    plant, supervisor, station = service.lab.plant, service.lab.supervisor, service.station

    def command(tag, close):
        with service.lock:
            plant.command(tag, close, "operator")
        wait(service, lambda: not plant.in_progress(tag))
        print(f"{tag} {'close' if close else 'open'} -> {plant.breakers[tag].position} "
              f"{plant.breakers[tag].failure or ''}")
        time.sleep(1)

    def transfer(target):
        with service.lock:
            supervisor.acknowledge()
            supervisor.start("transfer", target=target)
        wait(service, lambda: supervisor.status in ("done", "held"))
        print(f"transfer to {target} -> {supervisor.status} {supervisor.reason}")
        time.sleep(1)

    wait(service, lambda: all(r.get("peer") == "1" for r in station.reports.values())
         and station.centre_view()["Q3"] == "closed")
    time.sleep(1)
    command("Q3-1", False)
    command("Q3-5", False)
    command("Q2-1", True)                  # refused by the IED: Q3 is closed
    transfer("Q2-1")
    command("Q3", True)                    # refused by the IED: Q2-1 is closed
    transfer("Q3")
    station.centre.send("gi")              # a second general interrogation
    time.sleep(1)
    station.centre.send("command 100 0")   # refused: the gateway is monitoring only
    time.sleep(1)
    with service.lock:
        supervisor.acknowledge()
        supervisor.auto = True
        plant.set_available("utility", False)
    wait(service, lambda: supervisor.status in ("done", "held"), 60)
    print(f"utility outage -> {supervisor.status} {supervisor.reason}")
    time.sleep(1)
    with service.lock:
        plant.inject_fault("load_bus")                 # BUSPROT trips the zone over GOOSE
    wait(service, lambda: plant.lockouts["load_bus"] and not plant.is_closed("Q2-1"))
    print("load-bus fault -> cleared by bus protection")
    time.sleep(2)


def run_scenario(wiring=None):
    service, clock = Service("normal", 1.0), None
    service.lab.supervisor.auto = False
    try:
        service.attach_ieds(wiring=wiring, iec104=True)
        clock = threading.Thread(target=service.clock, daemon=True)
        clock.start()
        scenario(service)
    finally:
        service.running = False
        if clock:
            clock.join(2)
        service.close()


def capture_files(out, names):
    for name in names:
        print(f"{(out / name).resolve()}  {(out / name).stat().st_size} bytes")


def main():
    parser = argparse.ArgumentParser(description="Record microgrid MMS and IEC 104 captures")
    parser.add_argument("--tshark", default=shutil.which("tshark") or r"C:\Program Files\Wireshark\tshark.exe")
    parser.add_argument("--out", default="build/captures")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    mms = " or ".join(f"host {host}" for host in MMS_HOSTS.values())
    captures = [start_capture(args.tshark, out / "microgrid-mms.pcap", f"tcp port {MMS_PORT} and ({mms})"),
                start_capture(args.tshark, out / "microgrid-iec104.pcap",
                              f"tcp port {IEC104_PORT} and host {IEC104_HOST}")]
    try:
        run_scenario()
    finally:
        time.sleep(1)
        for process in captures:
            process.terminate()
            process.wait(10)
    capture_files(out, ("microgrid-mms.pcap", "microgrid-iec104.pcap"))


if __name__ == "__main__":
    main()
