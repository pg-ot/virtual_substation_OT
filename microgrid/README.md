# Virtual microgrid lab

Fictional, illustrative training model of the 18-breaker microgrid in
[build-spec-v0.2](../docs/microgrid/build-spec-v0.2.md). It is separate from the SS-01
feeder lab. Bay IEDs with real IEC 61850 MMS and GOOSE are being added in phases, with an
IEC 104 gateway and optional Modbus TCP for the inverter-based equipment. Bays without an
IED are modelled in the plant.

## Run

From the repository root, with Python 3.10 or later and no extra packages:

```powershell
python -m microgrid.server
```

Open http://127.0.0.1:8095/. Options: `--port`, `--lineup normal|legacy`, `--speed`.

```powershell
python -m unittest discover -s microgrid/tests -t .
```

The server binds to loopback and has no authentication. Operator and instructor
(scenario) requests share one endpoint. Separate them before any participant access.

## Bay IEDs

The plan has 11 logical IEDs. Eight publish GOOSE; FLEX, ESSENTIAL and FACILITIES only
subscribe.

| Phase | IEDs | Switches | GOOSE published | State |
|---|---|---|---|---|
| 0 | TRANSFORMER, MICRO_IN | Q3, Q1-3, Q2-1, NE1 | GCB_TRANS_IN, GCB_MICRO_IN | Built |
| 1 | UTILITY, MOTOR | Q1, Q1-1, Q1-2 | GCB_UTILITY, GCB_MOTOR | Built |
| 2 | BESS, DER, GENSET | Q2D, Q2A, Q2B, Q2C, Q2E | GCB_BESS, GCB_DER, GCB_GENSET | Built |
| 3 | FLEX, ESSENTIAL, FACILITIES | Q2, Q3-1 to Q3-5, Q1A | none | Built |
| 4 | BUSPROT | none | GCB_ZONE | Built |

Current subscriptions:

| IED | Listens to |
|---|---|
| MOTOR | UTILITY |
| TRANSFORMER | MICRO_IN, UTILITY |
| MICRO_IN | TRANSFORMER, MOTOR, BESS, DER, GENSET |
| BESS | UTILITY, MICRO_IN, DER, GENSET |
| DER | MOTOR, MICRO_IN, BESS, GENSET |
| GENSET | UTILITY, MICRO_IN, BESS, DER |
| FLEX | TRANSFORMER, MICRO_IN, GENSET |
| ESSENTIAL | TRANSFORMER, MICRO_IN, BESS |
| FACILITIES | BUSPROT |
| BUSPROT | nothing |

TRANSFORMER, MICRO_IN, BESS, DER, GENSET, FLEX, ESSENTIAL and FACILITIES also listen to
BUSPROT. All 18 breakers and NE1 belong to an IED. All 11 planned logical IEDs exist.
All run one program ([bays.hpp](ied/src/bays.hpp)) with models generated from
[microgrid.scd](ied/scl/microgrid.scd), using the libIEC61850 1.6.1 copy in this
repository (GPLv3).

| Link | What runs |
|---|---|
| Supervisor to IED | MMS: select-before-operate with enhanced security, buffered reports |
| IED to IED and observer | Layer 2 GOOSE on Linux, or a UDP **bench link that is not GOOSE** |
| IED to plant | Private field I/O (contacts and coils) |

## Virtual station network (Linux, real GOOSE)

Each device runs in its own network namespace with its own MAC and IP.

| Device | Station `192.168.10.0/24` | Supervisory `192.168.20.0/24` |
|---|---|---|
| UTILITY | .11 | |
| MOTOR | .12 | |
| TRANSFORMER | .13 | |
| MICRO_IN | .14 | |
| BESS, DER, GENSET | .15, .16, .17 | |
| FLEX, ESSENTIAL, FACILITIES | .18, .19, .21 | |
| BUSPROT | .22 | |
| Supervisor, plant and HMI (the Linux host) | .20 | |
| IEC 104 gateway | .30 | .30 |
| Control centre | | .40 |

Field wiring uses a third network, `192.168.30.0/24`, so it never appears on the station
bus. MAC addresses are `02:00:c0:a8:<network>:<host>` in hexadecimal.

```bash
sudo apt install build-essential cmake tcpdump
sh microgrid/ied/netlab.sh serve     # HMI at http://127.0.0.1:8095/, also from Windows under WSL2
sh microgrid/ied/netlab.sh record    # microgrid-station.pcap and microgrid-supervisory.pcap
sh microgrid/ied/netlab.sh test      # IED tests over GOOSE
```

The script uses `sudo` for the network and the processes on it, and removes everything it
creates. The whole lab then runs as root: keep it on an isolated machine. The network is
internal to that Linux host; other computers cannot reach these addresses.

Tested on Ubuntu 22.04 under WSL2. Not tested: separate hosts or containers, a physical
switch, VLAN priority handling, timing under load.

### Enterprise segment and segmentation probe

An extra network namespace, `mg-enterprise` (`192.168.20.50`), has no IED or process in
it: it stands in for a workstation outside OT, for a red team to probe reachability from.
It is always wired onto the supervisory network only, so it can reach the IEC 104 gateway
but nothing else:

```bash
sudo ip netns exec mg-enterprise nc -zv 192.168.20.30 2404   # reaches it: the one approved path
sudo ip netns exec mg-enterprise nc -zv 192.168.10.13 102    # refused: no interface onto the station network
```

`up`/`serve` take `--flat`, which also wires it onto the station network, as if the two
had never been segmented -- run the same probe with and without `--flat` to show the
difference:

```bash
sh microgrid/ied/netlab.sh serve --flat
```

`netlab.sh test`/`record` always run segmented (no `--flat`); the enterprise probe is
exercised automatically by `microgrid.tests.test_ieds.EnterpriseSegment`.

### Windows, bench link

```powershell
$cmake = "C:\Program Files (x86)\Microsoft Visual Studio\2019\BuildTools\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"
```

```powershell
& $cmake -S microgrid/ied -B build/microgrid-ied -G "Visual Studio 16 2019" -A x64
```

```powershell
& $cmake --build build/microgrid-ied --config Release --target mg-all
```

```powershell
python -m microgrid.server --ieds bench
```

The IED tests run in real time (about 80 s) and are skipped if the IEDs are not built.

### Independent checks (not conformance testing)

Run on 4 December 2026 with tools that share no code with the lab:

| Check | Tool | Result |
|---|---|---|
| MMS, the ten IEDs with switches: browse, read, buffered report with general interrogation, select-with-value and operate, refused direct operate, refused interlocked close, refused status write | iec61850bean 1.9.0, bench link, Windows | 84 of 84 checks passed (open, close and interlock refusal on the incomer IEDs only) |
| MMS dissection of the two incomer IED associations | tshark 4.4.8 | No malformed or error items |
| Station network recording: MMS on port 102 from 11 IEDs, GOOSE from eight publishers, no field traffic | tshark 4.4.8 | No malformed or error items |
| Supervisory network recording: IEC 104 between gateway and control centre | tshark 4.4.8 | No malformed or error items |
| Clock-skew test hook: an injected offset appears in the reported `t` over MMS | iec61850bean 1.9.0, bench link | Measured delta matched the commanded skew |

```powershell
$env:MG_BEAN_LIBS = "<folder with the iec61850bean jars>"
```

```powershell
$env:MG_TSHARK = "C:\Program Files\Wireshark\tshark.exe"
```

```powershell
$env:MG_CAPTURE_DIR = "build/captures"
```

```powershell
python -m unittest -v microgrid.tests.test_interop
```

The MMS check needs a JDK and the built IEDs. The GOOSE check reads the capture that
`netlab.sh test` saves.

Observed: GOOSE advertises a time-allowed-to-live of 60 ms just after a change and
1,500 ms when stable. On a loaded host a late retransmission could briefly mark a peer
unavailable. That withdraws closes, so it fails safe.

### Open conformance gaps

- **No conformance claim** under IEC 61850-10 or any other test specification.
- **SCL not validated** against the official schema. The model generator accepting it is
  not validation.
- **Data model is minimal.** Logical nodes were written without the standard's tables and
  mandatory data objects are likely missing. Complete them from an authorised copy.
- Not exercised: buffered-report replay after reconnect (the supervisor's client purges
  the buffer), select timeout and cancel, test and simulation flags, time synchronization
  and time quality, IEC 62351 security.
- IEC 104 is tested only against a control centre built on the same lib60870, plus
  Wireshark dissection. Commands, redundancy and TLS are not implemented or tested.

### Regenerating the IED models

The SCD and `.cfg` files are generated from [generate.py](ied/scl/generate.py) and
committed. Java is needed only after changing it:

```powershell
python microgrid/ied/scl/generate.py
```

### Interlock behaviour

- A motor feeder close needs: valid UTILITY data, utility present with Q1 closed, and no
  uncleared motor trip.
- A source close (BESS, DG1, G1, G2) needs its equipment ready, no microgrid-bus lockout
  and valid data from the other source bays. Onto a dead bus it also needs NE1 closed and
  every other source breaker confirmed open and idle. Onto a live bus it needs the
  scripted synchronism check; DG1 never parallels the motor-generator sets.
- DER opens Q2B or Q2C by itself when MOTOR reports that drive lost. If MOTOR data is
  missing or stale it does not act.
- Load feeder IEDs refuse a close only for their zone lockout; ESSENTIAL also refuses
  water services while BESS reports forming on reserve. Capacity, pickup and refusing to
  energize connected load from a dead bus stay with the supervisor, because the feeder
  IEDs publish no GOOSE.
- FACILITIES always refuses Q1A.
- An IED handles one operation per switch; different switches of a bay may move together.
- An incomer close needs: valid peer data, peer breaker open with no close in progress,
  own source path healthy, load bus dead, no lockout, and for Q2-1, NE1 closed.
- Before driving a close, the IED publishes its intent, waits 150 ms and checks again.
  Two simultaneous requests therefore cannot both proceed while peer messages arrive
  within that time. A longer delay is not covered.
- Lost, expired or invalid-quality peer data withdraws the close. Closed breakers stay closed.
- Capacity permission stays with the supervisor. A client talking MMS directly to an IED
  bypasses it; the bay interlocks still apply.
- Feeder, motor, source and transformer protection trips act directly on the breaker and
  need no IED or station link. Bus faults are the exception, below.
- MMS has no authentication. IEDs bind to loopback unless `--bind` says otherwise.
- `--test-hooks` lets the test suite mute a publisher, drop a subscription, or set a wrong
  clock (`clock-skew <signed ms>`) through each IED's stdin. Nothing outside the test suite
  passes this flag yet, so a facilitator cannot reach these hooks in a normal run, and
  `reset` does not clear them. The
  skew shows up only in that IED's own reported point timestamps over MMS and, via the
  gateway, IEC 104 -- never in GOOSE, which times itself independently.

### Bus protection

With the IEDs running, a load-bus or microgrid-bus fault is seen only by `BUSPROT`. It
latches the zone and publishes `GCB_ZONE`. Each subscriber latches its own lockout and
trips its breakers in that zone.

| Zone | Breakers |
|---|---|
| Load bus | Q3, Q2-1, Q3-1 to Q3-5 |
| Microgrid bus | Q2-1, Q2, Q2A to Q2E |

- The latch survives loss of further `GCB_ZONE` messages.
- A close inside a zone needs valid `BUSPROT` data and no latch.
- Reset is by hand: clear the fault, then reset the lockout. This reaches the IEDs over the
  private field wiring, not over MMS or GOOSE. A forged trip therefore stays latched until
  reset, even though the real publisher reports healthy.
- If `BUSPROT` is down, a bus fault is **not cleared**. The lab raises
  `..._fault_uncleared`. No backup protection is modelled.

### MMS on port 102 (single computer, bench link)

The 11 IEDs listen on `127.0.0.2` to `127.0.0.12`, port 102. On Windows another service may already listen on port 102 on all
addresses; stop it while the lab runs and start it again afterwards. On Linux, ports below
1024 need privilege. `MG_MMS_PORT` selects another port for development.

### IEC 104

Needs lib60870 2.4.1 (GPLv3) as `containers/deps/archives/lib60870-2.4.1.tar.gz`, the
archive and SHA-256 named in `containers/deps/prepare.cmake`. Build target `mg-all`.

```powershell
python -m microgrid.server --ieds bench --iec104
```

The gateway reads the IEDs over MMS and serves port 2404; a control centre process
connects, starts data transfer and interrogates. Monitoring is always live. What a
remote double-command (open/close a switch) does is set by `--iec104-policy`
(`python -m microgrid.server`) or `--iec104-policy` (`netlab.sh`/`netlab.py serve`),
default `visibility`:

| Policy | A remote open/close request | Monitoring |
|---|---|---|
| `visibility` (default) | Refused and recorded (`REFUSED type ...`) | Live |
| `accept` | Forwarded as a real select-then-operate over MMS to the owning IED, exactly as an authorised local client would see it; the IED's own interlocks still apply | Live |
| `disabled` | The listener never opens at all, so a remote master cannot even connect | Unavailable |

Common address 1. The address is a base per IED plus an offset.

Bases: TRANSFORMER 100, MICRO_IN 200, UTILITY 300, MOTOR 400, BESS 500, DER 600,
GENSET 700, FLEX 800, ESSENTIAL 900, FACILITIES 1000, BUSPROT 1100.

| Offset | Point | Type |
|---|---|---|
| 0 to 2 | Switch positions, in the order listed for the IED | Double point |
| 10 to 12 | Close permitted | Single point |
| 20 | Source path available | Single point |
| 21 | Lockout | Single point |
| 22 | Load bus (MOTOR, UTILITY: utility bus) live | Single point |
| 23 | Close pending | Single point |
| 24 | All GOOSE subscriptions valid | Single point |
| 25, 26 | ESSENTIAL only: UPS on battery, UPS charge low | Single point |
| 27, 28 | BUSPROT only: load-bus trip, microgrid-bus trip | Single point |
| 29 | Gateway's MMS association up | Single point |
| 30 upward | Each subscription | Single point |

Time tags are the IED's source time in UTC. Measurements such as battery charge, fuel level and power are not reported upstream.

### Modbus TCP (BESS, DER, GENSET equipment interface)

Needs the third-party `pymodbus` package (`pip install pymodbus`, BSD-3-Clause) -- the
only non-standard-library dependency anywhere in the lab, and only if `--modbus` is used.
Independent of the IEC 61850 IEDs and `--ieds`; it reads and writes the plant directly,
standing in for the real equipment's own Modbus interface.

```powershell
python -m microgrid.server --modbus
```

```bash
sh microgrid/ied/netlab.sh serve --modbus    # binds on the station network's host address
```

One TCP server, port 502 by default (`--modbus-port`), with the three devices as
separate unit (device) IDs -- the conventional Modbus TCP arrangement, not one port
per device. See [modbus.py](modbus.py) for the full, illustrative, SunSpec-inspired
holding-register layout. In short: readiness, connected, output power, an alarm flag,
state of charge/fuel/inverter mode, and one writable setpoint, a 0.0-100.0 % power
limit that curtails the device's rating in the plant's dispatch.

| Device | Unit ID |
|---|---|
| BESS | 1 |
| DER (PV inverter) | 2 |
| GENSET | 3 |

Port 502 needs root on Linux, same as MMS port 102; `--modbus-port` picks another one
for development without privilege.

Tested with `pymodbus`'s own client (`microgrid.tests.test_modbus`): telemetry matches the
plant, the limit write reaches `plant.limits` and is reflected back, a write to one unit
ID does not touch another, and out-of-range, read-only or unknown-unit-ID requests are
refused. Not tested against an independent Modbus client or a real SunSpec device -- the
register layout borrows SunSpec's spirit (scaled values, a power limit point) without
claiming to implement any SunSpec model.

### Recording captures

```powershell
python -m microgrid.record
```

Writes `build/captures/microgrid-mms.pcap` and `microgrid-iec104.pcap` from a short
switching scenario with a utility outage and a load-bus fault, using tshark on the loopback interface. Stop a
running lab first. These show loopback addresses and no GOOSE; use `netlab.sh record` for
participant captures.

For the full picture (architecture, challenge hooks, scoring observables, known issues,
gaps and decisions) see the
[challenge-author context pack](../docs/microgrid/CHALLENGE-AUTHOR-CONTEXT.md).

## Layout

| File | Owns |
|---|---|
| `ratings.py` | Lab values and the two lineups |
| `plant.py` | Breaker feedback, interlocks, energization, power balance, BESS, DG1, UPS, faults |
| `supervisor.py` | Outage recovery, return to utility, transfer, load shedding |
| `lab.py` | One simulation clock and the request interface |
| `server.py`, `web/index.html` | HTTP, server-sent events and the HMI |
| `fieldio.py`, `station.py` | Field wiring and the IED, observer and MMS client processes |
| `netlab.py`, `ied/netlab.sh` | Virtual station network |
| `ied/` | SCL generator and models, C++ IED runtime, MMS client, observer, IEC 104 programs |
| `goose_pcap.py` | GOOSE decoder used to compare captures with records |
| `record.py` | MMS and IEC 104 capture recording |
| `modbus.py` | Modbus TCP equipment interface for BESS, DER and GENSET |

## Try it

1. Switch **Utility source** off. Essential services ride on the UPS, return through the
   battery within seconds of simulation time, then DG1 takes the forming role.
2. Switch it on again, wait 60 s and choose **Return to utility**.
3. Set Q3 to **Fails to move** and repeat the outage: the sequence holds and Q2-1 stays open.
4. Inject a DG1 start failure and run at 60x to watch the battery reserve act.

## Behaviour chosen during implementation

These are not settled by the specification; change them if you want something else.

- Closing Q2-1 applies the pickup rule to all feeders already closed. From the normal
  lineup, a transfer to the motor-generator sets is refused until load is reduced.
- The inverter follows the motor-generator sets and stops when they are lost; it does
  not take over by itself. It does take over if DG1 is lost while it is following DG1.
- Scripted synchronism needs 2 s on a live bus. DG1 cooldown is 30 s.
- Breaker travel is 0.2 s and the feedback deadline 2 s.
- Battery charging is lossless; the 0.92 efficiency applies to discharge.
- Overload trips the forming source after 10 s above continuous or 1 s above short-term.
- A breaker that fails to open on a fault raises an alarm only. No breaker-failure backup.
- Without `--ieds`, all interlocks are evaluated in the plant.
- Transformer and bus faults are scripted states.
- The Modbus power-limit setpoint curtails BESS and GENSET discharge/output rating and PV
  availability; it does not limit BESS charging, and resets to 100 % on `reset`.

## Red-team / blue-team mechanics

Built to run the same scripted event twice, once with a control absent and once present,
per `docs/microgrid/build-spec-v0.2.md`'s philosophy. None of these claim to follow any
specific published guideline; they exercise generic themes (authentication, segmentation,
log correlation) that such guidelines typically cover.

| Mechanism | Absent | Present |
|---|---|---|
| `--iec104-policy` | `accept`: any remote master can open/close a switch | `visibility` (default) refuses and records it; `disabled` closes the listener entirely |
| `--flat` (enterprise segment) | wires the enterprise probe onto the station network too | segmented (default): it reaches only the IEC 104 gateway |
| `clock-skew` test hook | — | a wrong, signed-millisecond offset on one IED's own reported timestamps, for a log-correlation exercise; visible over MMS and IEC 104, never in GOOSE |

Bus protection (`BUSPROT`) and the incomer interlock (Q3/Q2-1 mutual exclusion) are
always present; run a scenario with and without the IED started at all for that
comparison instead of a flag.

## Measured in the model

With DG1 failed and PV unavailable, from a 90 % battery: essential plus water for about
1.6 h until the 30 % reserve sheds water, essential alone for about 0.4 h more until the
20 % cut-off, then about 18 minutes on the UPS.
