# Virtual microgrid lab: context pack for challenge authors

Audience: the team that will design, build and run the red-team / blue-team challenges on
this lab. Written so a new person can start without asking the builders.

State described: branch `feature/microgrid-increment-1`, built and tested at commit
`7611086` (4 December 2026), documentation updated after. Nothing is pushed to a remote.
Companion documents: [build-spec-v0.2.md](build-spec-v0.2.md) (the plan this lab was built
from) and [../../microgrid/README.md](../../microgrid/README.md) (run and protocol details).

> **Everything in this lab is fictional and illustrative.** No value is equipment data. No
> part claims conformance to IEC 61850, IEC 60870-5-104, Modbus, IEC 62443 or any CEA
> guideline. Do not present any number or behaviour as engineering evidence.

---

## 0. How to read this document

| If you are... | Read |
|---|---|
| Starting today | 1, 2, then 6 |
| A challenge author (security / CTF) | 1, 2, 5, 6, 7, 10, 11, 12, 15 |
| An OT / electrical subject-matter expert | 1, 3, 4, 8, 9, then 14 (glossary) |
| Infrastructure / build owner | 2, 5, 12, 13, 16 |
| An instructor / facilitator | 1, 2, 6, 7, 11 |
| Reviewing readiness | 1.3, 11, 12 |

Section map: 1 Overview · 2 Quick start · 3 The site and electrical model · 4 Control logic
· 5 Network and protocol architecture (with a diagram) · 6 Challenge hooks (every lever) · 7 What a scorer can
observe · 8 Measured behaviour · 9 Fidelity: what is safe to teach · 10 Threat model and
worst cases · 11 Challenge feasibility against the plan · 12 Known issues and gaps · 13
Testing · 14 Glossary · 15 Rules for authors · 16 Repository, versions, licensing · 17
Decisions that need an owner · Appendices A to D.

---

## 1. Overview

### 1.1 What this is for

A testbed for challenges that build awareness of cyber-security guidance for electricity
infrastructure (the CEA 2026 guidelines are the intended reference). The lab is a fictional
site with a utility connection and a microgrid (battery, PV, diesel genset, two
motor-generator sets, UPS), 18 breakers, and the protection and control equipment a real
site would have, running real industrial protocols on a virtual network.

Design philosophy from the spec: run the same scripted event twice, once with a control
absent and once present, so participants see what the control changes. The lab ships some of
those controls as switches (section 6.2).

### 1.2 What is built

| Layer | Content |
|---|---|
| Plant model | Deterministic electrical process: breakers, interlocks, energization, active-power balance, battery, genset, UPS, PV, scripted faults |
| Supervisor | Automatic outage recovery, return to utility, transfer, load shedding |
| 11 logical IEDs | One C++ program, 11 configurations. Real IEC 61850 MMS (port 102) and GOOSE |
| IEC 60870-5-104 | A gateway (MMS client of every IED, 104 server) and a control centre |
| Modbus TCP | One server on port 502; BESS, DER (PV), GENSET as unit IDs 1, 2, 3 |
| Virtual station network | Linux network namespaces, own MAC and IP per device, real Layer 2 GOOSE |
| HMI | Single-line view, event log, instructor scenario controls |
| Teaching switches | Remote-command policy, flat-network switch, clock skew, Modbus limit |
| Tests | 87 Windows tests, 36 Linux tests over real GOOSE, 84 independent MMS checks |

### 1.3 What is NOT built (the challenge layer)

| Missing | Why it matters to you |
|---|---|
| Challenges C1 to C8 | None exist; this pack is what you build from |
| Scoring and flags | No scorer service; no flag is ever issued |
| Deliberate-weakness registry and hardened profile | Not written; the spec requires both |
| Per-team instances, participant access path | One instance on fixed addresses; nothing outside the host can reach it |
| Instructor controls beyond the HMI | No pause, no single-challenge reset, no ground-truth log reader |
| GOOSE-forging, MMS-attack and IEC 104-attack tooling | Not built; some SS-01 scripts may be adaptable (section 16.4) |
| CEA clause mapping | Blocked: the real CEA 2026 document has not been provided |

### 1.4 Trust levels (how far to rely on each part)

| Part | Confidence | Basis |
|---|---|---|
| Switching logic, interlocks, sequences | High | 35 acceptance tests plus IED tests |
| MMS and GOOSE behaviour | Medium to high | Tested against an independent client (iec61850bean) and Wireshark; not conformance-tested |
| IEC 104 | Medium | Wireshark dissection and the same-library control centre only |
| Modbus | Medium | pymodbus's own client only |
| Continuous electrical behaviour (voltage, frequency, protection) | None | Not simulated |
| Timing realism | Low | Restoration in 3.5 s versus a 30 s plan target |
| Test hooks as a facilitator tool | Low | Only reachable from the test suite today (section 6.3) |

---

## 2. Quick start

### 2.1 Prerequisites

- Python 3.10 or later. No packages needed except `pymodbus` if you use Modbus
  (`pip install pymodbus`).
- To run bay IEDs: build them once. Linux needs `build-essential cmake tcpdump`; Windows
  needs Visual Studio 2019 Build Tools (cmake commands in the microgrid README).
- For independent checks: a JDK and the iec61850bean jars (`MG_BEAN_LIBS`), Wireshark's
  `tshark` (`MG_TSHARK`).

### 2.2 Three ways to run it

| Goal | Command | What you get |
|---|---|---|
| Electrical model and HMI only, nothing else needed | `python -m microgrid.server` | Plant, supervisor and HMI at http://127.0.0.1:8095/, bays modelled in the plant, no protocols |
| Real IEDs on one Windows or Linux computer | `python -m microgrid.server --ieds bench --iec104` | MMS on 127.0.0.2 to .12 port 102, IEC 104 on 127.0.0.1:2404, peer link is a **UDP bench link, NOT GOOSE** |
| The full lab with real GOOSE and real addresses (Linux, root, WSL2 works) | `sh microgrid/ied/netlab.sh serve` (add `--modbus`, `--flat`, `--iec104-policy accept` as needed) | 11 IEDs in their own namespaces, MMS and GOOSE on 192.168.10.0/24, IEC 104 on 192.168.20.0/24 |

Add `--modbus` (optionally `--modbus-port N`) to the first two for Modbus.

On Linux, `sh microgrid/ied/netlab.sh record` produces `microgrid-station.pcap` and
`microgrid-supervisory.pcap`; `sh microgrid/ied/netlab.sh test` runs the IED tests over real
GOOSE.

### 2.3 What you should see

Open http://127.0.0.1:8095/. Switch **Utility source** off in "Scenario: conditions".
Within about 4 simulated seconds the battery has energized the microgrid and essential
services are back; at about 18 seconds DG1 takes over (section 8). If this happens, the lab
works.

### 2.4 Common problems

| Symptom | Cause | Fix |
|---|---|---|
| "Cannot use 127.0.0.2:102 ..." | Another service holds port 102 on Windows | Stop it while the lab runs, restart afterwards |
| "Permission denied" on port 102 or 502 | Ports below 1024 need privilege on Linux | Run via `netlab.sh` (uses root) or set `MG_MMS_PORT` / `--modbus-port` |
| 127.0.0.1 refused to connect | The lab is not running | Start it (section 2.2) |
| IED tests are skipped | IEDs not built | Build them (microgrid README) |
| "Modbus needs the pymodbus package" | Not installed | `pip install pymodbus` |
| Wireshark shows loopback addresses and no GOOSE | You are on the Windows bench link | Use the Linux network lab for participant-style captures |
| Browser pane or script cannot reach the HMI from another machine | The HMI binds to loopback and rejects other Host headers | By design; see section 12 |

---

## 3. The site and electrical model

Values from `ratings.py`; configurable; illustrative.

### 3.1 Topology

![Single-line diagram, normal lineup](single-line-diagram.svg)

Single-line diagram of the normal lineup ([single-line-diagram.svg](single-line-diagram.svg)): breaker
states, energized and de-energized paths, the Q3 / Q2-1 interlock and the two bus-protection
zones. The text version follows.

```
 Utility -- Q1 --+-- Q1-1 -- M2 -- G2 --Q2B--+
                 +-- Q1-2 -- M1 -- G1 --Q2C--+
                 +-- Q1-3 -- Transformer -- Q3 --+-- LOAD BUS -- Q3-1 admin, Q3-2 water,
                                                 |               Q3-3 essential (UPS), Q3-4 facilities,
                                                 |               Q3-5 workshop
                                   Q2-1 (incomer)+
                                                 |
                                         MICRO BUS -- Q2 EV, Q2A PV, Q2B G2, Q2C G1,
                                                      Q2D BESS, Q2E DG1, NE1 earthing, (Q1A G3: inert)
```

18 breakers plus NE1, the microgrid neutral earthing contactor (not one of the 18). One load
bus, one microgrid bus, joined only by the incomer Q2-1. **Q3 and Q2-1 must never both be
closed.** The system is stated as 415 V, 3-phase, 50 Hz in the spec only; the model has no
voltage or frequency variable.

Normal lineup, closed: Q1, Q1-1, Q1-2, Q1-3, Q3, Q2A, Q2B, Q2C, Q2D, Q3-1 to Q3-5, NE1.
Open: Q2-1, Q2E, Q2, Q1A. A `legacy` lineup reproduces the original HTML simulator.

### 3.2 Sources

| Source | Rating | Notes |
|---|---|---|
| Transformer | 40 kW limit | A capacity limit on the load bus, not a source model; 50 kVA nameplate in the spec |
| G1, G2 (motor-generator sets) | 14 kW each | Exist only while the utility drives M1 and M2; they cannot ride through a utility loss |
| PV | 5 kW | Follows the forming source; curtailed, never forming |
| BESS | 22 kW continuous, 26.4 kW short term, 44 kWh | SOC ceiling 90 %, black-start minimum 30 %, cut-off 20 %, charge up to 11 kW, 0.92 efficiency on discharge only |
| DG1 genset | 30 kW continuous, 33 kW short term, largest step 15 kW, minimum 9 kW | 100 L fuel, 0.3 L/kWh, start 15 s, cooldown 30 s |
| UPS | 3 kWh, 2 kW recharge | Feeds the essential feeder only |

### 3.3 Loads

| Breaker | Load | Running kW | Pickup factor | Shed order (1 = first) |
|---|---|---|---|---|
| Q3-3 | Essential services | 10.0 | 1.0 | never |
| Q3-2 | Water | 5.0 | 1.5 | 5 |
| Q3-1 | Administration | 7.5 | 1.2 | 4 |
| Q3-4 | Facilities and M3 | 3.0 | 1.5 | 3 |
| Q3-5 | Workshop | 6.0 | 1.5 | 2 |
| Q2 | EV charging (microgrid bus) | 5.0 | 1.0 | 1 |

Load-bus demand in the normal lineup is 31.5 kW, above the 28 kW the two motor-generator sets
can supply, which is why they cannot carry the load bus alone.

### 3.4 Timing constants

Breaker travel 0.2 s; feedback deadline 2 s; outage confirmation 2 s; utility must be healthy
60 s before return; synchronism 2 s; overload trip 10 s above continuous or 1 s above
short term; bus fault must clear within 1.5 s or it is an alarm; simulation tick 0.1 s.

### 3.5 What the model contains and does not

Contains: discrete energized states, an active-power (kW) balance, energy integration (SOC,
UPS, fuel), breaker mechanics (delay, stuck, intermediate), scripted faults and lockouts.
Does not contain: voltage, frequency, reactive power, power factor, fault current, protection
grading, inverter or governor dynamics, starting transients, real synchronism (section 9).

---

## 4. Control logic

Source: `plant.py`, `supervisor.py`, and the IED interlocks in `ied.cpp`.

### 4.1 Grid-forming role

Exactly one source forms the microgrid bus: `MG` (G1/G2 while utility-driven), `DG1` or
`BESS`. Motor-generator sets win while any is producing; a connected forming source keeps
the role; a following inverter takes over from a lost genset; losing the utility-driven sets
with nothing else connected leaves the bus dead. The BESS never takes over from the
motor-generator sets by itself. DG1 and the motor-generator sets are never paralleled.

### 4.2 Power balance (every tick)

- BESS forming: PV supplies up to load plus charge demand; the BESS covers the rest.
- DG1 or MG forming: the BESS charges (max 11 kW, only below 90 % SOC) from spare capacity;
  PV is curtailed so DG1 stays at or above 9 kW; the source carries the rest.
- SOC, UPS energy and fuel integrate each tick. SOC at or below 20 % trips Q2D; empty fuel
  fails DG1; overload trips the forming source after 10 s (continuous) or 1 s (short term).

### 4.3 Interlocks (enforced by the plant, and by the IEDs when running)

- **Incomers:** Q3 needs Q2-1 confirmed open, a healthy transformer path, a dead load bus and
  connected load within 40 kW. Q2-1 needs Q3 confirmed open, a live microgrid, a dead load
  bus, NE1 closed and the pickup rule for every feeder already closed.
- **Sources:** onto a dead bus: NE1 closed, no feeder or EV load connected through the bus,
  BESS SOC at least 30 %. Onto a live bus: the 2 s synchronism check. DG1 and the
  motor-generator sets exclude each other. G1/G2 need their drive running.
- **Loads:** pickup rule. On BESS reserve (SOC at or below 30 %) only essential may close.
- Q1A can never close. NE1 cannot open while the microgrid bus is live.
- **Pickup rule:** present load plus running kW times pickup factor must not exceed the
  forming source's short-term rating; present plus running must not exceed continuous; for
  DG1 the pickup step must not exceed 15 kW.
- **IED behaviour:** lost, expired or invalid peer data withdraws a close but never opens a
  closed breaker. Two simultaneous incomer closes are separated by a 150 ms intent guard.
  Capacity permission lives in the supervisor, not the IEDs.

### 4.4 Supervisor sequences

Each failed feedback holds the sequence; there is no automatic fallback.

- **Outage** (automatic 2 s after confirmed utility loss when `auto` is on): isolate
  incomers, motor feeders, sources, EV and all feeders and confirm both buses dead; close NE1
  and start DG1; black-start the bus with the BESS (SOC at least 30 %) or wait for DG1 (the
  UPS carries essential load; hold if neither works); close Q2-1; restore essential only;
  admit PV; wait for DG1, pass synchronism, close Q2E, hand DG1 the forming role (if DG1
  fails, BESS keeps forming and an alarm is raised). Remaining loads are released by the
  operator.
- **Return to utility:** needs 60 s of healthy utility. Close Q1-3, open Q2-1, open feeders,
  close Q3, restore feeders by priority, open Q2 and Q2E, restart the motor-generator sets
  through synchronism, reconnect BESS and PV, stop DG1.
- **Transfer** between Q3 and Q2-1: capacity checked before anything opens; open one
  incomer, wait for a dead bus, close the other (open transition).
- **Shedding:** when output exceeds the forming rating or the BESS is on reserve, one load is
  opened at a time in shed order and its feedback awaited.

### 4.5 Faults and protection

Bus faults (`load_bus`, `micro_bus`) and a transformer fault are scripted states. Without
IEDs the plant trips the zone and locks it out. With IEDs, only the BUSPROT IED sees a bus
fault: it latches the zone and publishes `GCB_ZONE`; every subscriber latches its own
lockout and trips its breakers in that zone. If BUSPROT is down the fault is **not cleared**
(alarm only; no backup protection). Lockouts reset by hand, only after the fault is cleared
and every zone breaker is confirmed open. Feeder, motor, source and transformer protection
trips act directly on the breaker with no IED or network.

| Zone | Breakers tripped and locked out |
|---|---|
| Load bus | Q3, Q2-1, Q3-1 to Q3-5 |
| Microgrid bus | Q2-1, Q2, Q2A, Q2B, Q2C, Q2D, Q2E |

---

## 5. Network and protocol architecture

### 5.0 Architecture at a glance

![Implemented architecture](architecture.svg)

The diagram shows what is built, in the station / bay / process level style, and lists what is
not built. Source: [architecture.svg](architecture.svg).

### 5.1 Processes

```
 Browser (HMI)                                   control centre (mg-control104)
      |  HTTP + SSE                                        |  IEC 104 (TCP 2404)
      v                                                    v
+---------------------------- Python main process ---------------------------+      +----------------+
| server.py  HTTP API + SSE + HMI page                                        |      | mg-gateway104  |
| lab.py     one simulation clock (0.1 s tick)                                |      | MMS client of  |
|   plant.py       breakers, interlocks, energization, power balance, faults  |<---->| all IEDs, IEC  |
|   supervisor.py  outage recovery, return, transfer, load shedding           |      | 104 server     |
| station.py  starts/talks to the IED processes   fieldio.py  field wiring    |      +----------------+
| modbus.py   one Modbus TCP server, unit IDs 1/2/3 (own thread + event loop) |
+--------------+----------------------------+---------------------------------+
               | MMS (via mg-adapter)       | field wiring (TCP, private)
               v                            v
      +-----------------+   GOOSE (Layer 2 on Linux; UDP "bench link" on Windows)
      | mg-ied  x 11    |<-------------------------------------------------->  mg-ied peers
      | one program,    |                                                      mg-observer
      | per-bay config  |
      +-----------------+
```

One Python process holds the plant, supervisor, HMI server, field-wiring server and Modbus
hub. Every IED, the MMS adapter, the observer, the IEC 104 gateway and the control centre are
separate C++ processes started by `station.py`. **The plant is ground truth.** IEDs get
breaker position and conditions only through the private field wiring, so a network attacker
cannot lie to an IED about the physical state, only about peer messages.

### 5.2 Networks (Linux network lab)

| Network | Subnet | Carries |
|---|---|---|
| Station | 192.168.10.0/24 | MMS (102) and GOOSE; Modbus (502) also binds here |
| Supervisory | 192.168.20.0/24 | IEC 104 only |
| Field | 192.168.30.0/24 | Private plant-to-IED wiring, never on the station bus |

| Device | Station network | Supervisory network |
|---|---|---|
| UTILITY, MOTOR, TRANSFORMER, MICRO_IN | .11, .12, .13, .14 | |
| BESS, DER, GENSET | .15, .16, .17 | |
| FLEX, ESSENTIAL, FACILITIES | .18, .19, .21 | |
| BUSPROT | .22 | |
| Supervisor, plant, HMI, Modbus (the Linux host) | .20 | |
| IEC 104 gateway | .30 | .30 |
| IEC 104 control centre | | .40 |
| Enterprise probe (namespace `mg-enterprise`, no process in it) | with `--flat` only | .50 |

MAC addresses `02:00:c0:a8:<network>:<host>`; GOOSE multicast `01:0C:CD:01:00:<xx>`. On the
Windows bench setup everything is on loopback (IEDs on 127.0.0.2 to .12 port 102).

### 5.3 The 11 logical IEDs

| IED | Switches | Publishes GOOSE | Listens to |
|---|---|---|---|
| UTILITY | Q1 | GCB_UTILITY | none |
| MOTOR | Q1-1, Q1-2 | GCB_MOTOR | UTILITY |
| TRANSFORMER | Q3, Q1-3 | GCB_TRANS_IN | MICRO_IN, UTILITY, BUSPROT |
| MICRO_IN | Q2-1, NE1 | GCB_MICRO_IN | TRANSFORMER, MOTOR, BESS, DER, GENSET, BUSPROT |
| BESS | Q2D | GCB_BESS | UTILITY, MICRO_IN, DER, GENSET, BUSPROT |
| DER | Q2A, Q2B, Q2C | GCB_DER | MOTOR, MICRO_IN, BESS, GENSET, BUSPROT |
| GENSET | Q2E | GCB_GENSET | UTILITY, MICRO_IN, BESS, DER, BUSPROT |
| FLEX | Q2, Q3-1, Q3-5 | none | TRANSFORMER, MICRO_IN, GENSET, BUSPROT |
| ESSENTIAL | Q3-2, Q3-3 | none | TRANSFORMER, MICRO_IN, BESS, BUSPROT |
| FACILITIES | Q1A, Q3-4 | none | BUSPROT |
| BUSPROT | none | GCB_ZONE | none |

Eight publishers, nine subscribers, 34 subscriptions. All 18 breakers and NE1 belong to an
IED. APPIDs: `0x1011` TRANSFORMER, `0x1012` MICRO_IN, `0x1013` UTILITY, `0x1014` MOTOR,
`0x1015` BESS, `0x1016` DER, `0x1017` GENSET, `0x1018` BUSPROT.

### 5.4 Protocols

| Protocol | Where | Implementation | Verified with |
|---|---|---|---|
| IEC 61850 MMS | Port 102 on every IED; the supervisor and gateway are clients | libIEC61850 1.6.1 | iec61850bean 1.9.0 (84 checks), tshark 4.4.8 |
| IEC 61850 GOOSE | IED to IED, Layer 2, Linux only | libIEC61850 | tshark, own decoder, observer |
| IEC 60870-5-104 | Gateway 192.168.20.30:2404 | lib60870 2.4.1 | tshark dissection only |
| Modbus TCP | One server, port 502 | pymodbus 3.11.4 | pymodbus's own client only |
| HTTP/SSE | HMI, 127.0.0.1:8095 | Python standard library | Own tests |
| Field wiring | Plant to IED | Private TCP text protocol | Own tests |

**MMS addressing.** A switch is `<IED>LD0/CSWI<n>.Pos` where `<n>` is its position in the
IED's switch list (section 5.3). Example: Q3-5 is `FLEXLD0/CSWI3.Pos`; Q3 is
`TRANSFORMERLD0/CSWI1.Pos`. Select-before-operate with enhanced security; direct operate,
interlocked closes and status writes are refused.

**IEC 104 addressing.** Common address 1. Information object address = IED base plus offset.
Position IOA for a switch = base + (switch number - 1): Q3 is 100, Q2-1 is 200, Q3-5 is 802.
Full map in Appendix C.

**Modbus map.** Unit IDs BESS 1, DER 2, GENSET 3; seven holding registers each; only register 3
(power limit, 0 to 1000 = 0.0 to 100.0 %) is writable. Full map in Appendix D.

### 5.5 Comparison with the reference architecture

Measured against a reference station / bay / process diagram with a remote control centre, OT
firewall, station-level HMI, microgrid controller, protocol gateway and engineering station,
five bay IEDs, a GOOSE network, CT/VT process level and supporting systems:

| Reference element | Implementation | Match |
|---|---|---|
| Remote control centre (IEC 104 master) | `mg-control104`, .40 | Yes, minimal |
| OT firewall | None; two networks and a dual-homed gateway | No |
| Protocol gateway (104 server, MMS client) | `mg-gateway104` | Yes |
| Microgrid controller (EMS, MMS client) | `supervisor.py` via `mg-adapter`, inside the Python process | Functionally |
| Local HMI / SCADA (MMS client) | Web HMI reads the plant directly, not an MMS client | Partly |
| Engineering station | None | No |
| Managed station network, MMS on 102 | Linux bridge; no managed-switch features | Partly |
| Bay IEDs (MMS server and GOOSE) | 11 IEDs against 5 | Yes, a superset |
| Separate GOOSE Layer 2 network | Same bridge as MMS; real GOOSE on Linux only | Partly |
| Process level with CT/VT | Plant model and private field wiring; contacts and coils only | Partly |
| Time server, IDS, logging, DER controllers | None; DER equipment is served from the plant over Modbus | No |

Cheapest additions, each a namespace on the existing network lab (an estimate, not built): an
OT firewall between the enterprise and supervisory networks, central logging, an IDS on a
mirrored port. A time server depends on the clock-basis decision (section 17, item 8).

---

## 6. Challenge hooks: every lever the lab gives you

### 6.1 HMI / HTTP API (the instructor side)

`POST http://127.0.0.1:8095/api/request` with `Content-Type: application/json`, a body of at
most 4,096 bytes, and a loopback Host header. Reply: `{"accepted": bool, "message": str}`
(HTTP 409 if refused, 400 if malformed). State: `GET /api/state` or the server-sent event
stream `GET /api/events`.

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8095/api/request -ContentType application/json `
  -Body '{"type":"available","key":"utility","value":false}'
```

| `type` | Parameters | Effect | Undo |
|---|---|---|---|
| `breaker` | `tag`, `close` (bool) | Operator command (refused while a sequence runs; interlocks apply) | Opposite command |
| `sequence` | `action`: `outage`, `return`, `transfer` (+`target` `Q3`/`Q2-1`), `abort`, `acknowledge` | Start, stop or clear a supervised sequence | `abort`, `acknowledge` |
| `auto` | `value` (bool) | Automatic outage recovery on or off. **Off for any scenario where recovery would mask the attack** | Toggle |
| `genset` | `action`: `start`, `stop` | Start or stop DG1 (stop refused while Q2E is closed) | Opposite |
| `available` | `key`: `utility`, `pv`, `bess`, `drive1`, `drive2`; `value` | Remove or restore a source. `utility` false starts an outage; `bess` false trips Q2D; `drive1/2` false trips the motor and generator breaker | `value` true |
| `fault` | `zone`: `load_bus`, `micro_bus`, `transformer` | Scripted fault. With IEDs, BUSPROT must trip it over GOOSE | `clear_fault`, then `reset_lockout` |
| `clear_fault` | `zone` | Remove the fault cause; lockout stays latched | |
| `reset_lockout` | `zone` | Hand reset; refused while the fault persists or a zone breaker is not open | |
| `mechanism` | `tag`, `delay` (0 to 10 s), `failMode`: empty, `stuck`, `intermediate` | Slow, stuck or half-open breaker | Empty `failMode`, `delay` 0.2 |
| `dg_start_fails` | `value` (bool) | DG1 fails to start | Toggle |
| `level` | `key`: `soc` (0 to 100), `ups` (0 to 3), `fuel` (0 to 100); `value` | Set battery, UPS or fuel level | Set again |
| `reset` | `lineup`: `normal`, `legacy` | Reload the plant and supervisor | |
| `speed` | `value` 1 to 600 | Clock speed. **Refused with IEDs: they run at 1x** | `1` |

`tag` is one of the 18 breaker tags or `NE1`. The HMI offers these as buttons and toggles
(conditions, faults, mechanisms, clock speed, SOC presets, DG1 failure).

### 6.2 Start-up switches (the "control absent / present" levers)

| Switch | Values | Effect |
|---|---|---|
| `--iec104-policy` | `visibility` (default), `accept`, `disabled` | `visibility`: remote open/close refused and recorded, telemetry live. `accept`: forwarded as real select-then-operate over MMS, bay interlocks still apply. `disabled`: IEC 104 listener never opens (monitoring also lost) |
| `--flat` (network lab) | off (default), on | Wires the enterprise namespace onto the station network as well, as if never segmented. Default: it reaches only the IEC 104 gateway |
| `--modbus`, `--modbus-host`, `--modbus-port` | | Serve BESS, DER, GENSET over Modbus. The write is unauthenticated, always |
| `--lineup` | `normal`, `legacy` | Starting breaker lineup |
| `--ieds` | `none`, `bench`, `netns` | Which IED/network mode |
| `--iec104` | | Run the gateway and control centre (needs `--ieds`) |

Segmentation probe from the enterprise namespace (Linux):

```bash
sudo ip netns exec mg-enterprise nc -zv 192.168.20.30 2404   # reaches the gateway: the one approved path
sudo ip netns exec mg-enterprise nc -zv 192.168.10.13 102    # refused when segmented, reachable with --flat
```

### 6.3 IED test hooks (caution: not a usable facilitator tool today)

Each IED, started with `--test-hooks`, accepts these lines on its standard input:

| Hook | Effect |
|---|---|
| `mute on` / `mute off` | Stop or resume that IED's GOOSE publishing |
| `drop-peer on` / `drop-peer off` | That IED ignores its GOOSE subscriptions (peer data goes stale) |
| `clock-skew <signed ms>` | A wrong source time on that IED's own MMS point timestamps (and so IEC 104); never in GOOSE |

**Reachability problem.** `--test-hooks` is passed only by the test suite
(`attach_ieds(test_hooks=True)`). There is no command-line flag or HTTP route for it, and the
Python process owns each IED's standard input. The README's "or a facilitator, via each IED's
stdin" is therefore not achievable in a normal run. Exposing these hooks (a flag plus an
instructor-only route) is a small change and a decision for you (section 17). Hook state is
also **not cleared by `reset`** (section 12).

### 6.4 Modbus write (the weak-setpoint lever)

Writing register 3 on unit 1, 2 or 3 sets a 0 to 100 % power limit on BESS, DER or GENSET.
Effects in the plant: BESS and DG1 continuous, short-term and step ratings scale by the
limit; PV availability scales by the DER limit; BESS charging is not limited; reset restores
100 %. There is no authentication, allowlist or read-only mode, so the weakness is always on
and there is no hardened variant yet.

```python
from pymodbus.client import ModbusTcpClient
c = ModbusTcpClient("192.168.10.20", port=502); c.connect()
c.write_register(3, 0, device_id=1)          # BESS limit to 0 %
```

### 6.5 Operator-side effects of attacks you can observe by hand

- **MMS direct operate path:** use any MMS client (SBO) against an IED; the plant records
  "another MMS client commanded the IED" and the HMI shows the new position.
- **IEC 104:** the lab's own `mg-control104` accepts `dselect <ioa> <0|1>` and
  `doperate <ioa> <0|1>` on its standard input (used by the tests). An attacker needs their
  own IEC 104 client for a participant exercise.
- **GOOSE:** no forging tool exists in this repository for the microgrid (section 16.4).

---

## 7. What a scorer can observe

The plan states: a flag is issued only when the scorer observes the required **physical
outcome**, never from a packet or acknowledgement. No scorer exists. These are the
observables available to build one.

### 7.1 `GET /api/state` (JSON, loopback only)

| Field | Meaning |
|---|---|
| `time`, `lineup` | Simulation seconds since reset; current lineup |
| `breakers.<tag>.position` | `open`, `closed`, `intermediate` (ground truth) |
| `breakers.<tag>.pending` / `.failure` | Command in flight; last failure text |
| `breakers.<tag>.ied` / `.block` | IED-owned; why a close is currently blocked |
| `available` | utility, pv, bess, drive1, drive2 |
| `lockouts`, `faults` | Per zone: `load_bus`, `micro_bus`, `transformer` |
| `bus` | Which buses are live; load via utility or microgrid |
| `forming` | `MG`, `DG1`, `BESS` or null |
| `power` | kW from `mg`, `bess`, `dg`, `pv` |
| `bess.soc`, `ups.kwh`, `ups.onBattery`, `dg.state`, `dg.fuel` | Energy state |
| `essential.supplied`, `essential.lostSeconds` | Whether essential services lost supply, and for how long |
| `violations` | `incomer_overlap`, `load_bus_fault_uncleared`, `micro_bus_fault_uncleared` |
| `events` | The latest 60 events, newest first. Each has `seq`, `t`, `origin`, `detail`, `kind`, `request` |
| `supervisor` | auto, sequence name, status, step, reason, alarms, per-incomer transfer blocks |
| `station.ieds.<IED>` | MMS up, peer subscriptions valid, field wiring connected |
| `station.iec104` | Switch positions **as the IEC 104 control centre sees them** |
| `station.iec104Policy`, `modbus` | Active policy; Modbus address and unit IDs |

Event `kind` values: `info`, `system`, `command`, `rejected`, `protection`, `feedback`,
`state`, `alarm`, `scenario`, `supervisor`.

### 7.2 Candidate scoring predicates (physical outcomes)

| Outcome | Predicate on state |
|---|---|
| Forged bus trip (no real fault) | `lockouts.<zone>` true while `faults.<zone>` false |
| Both incomers closed | `violations` contains `incomer_overlap` |
| Feeder tripped by an unauthorized client | `breakers.Q3-5.position` is `open` and the event log has a `command` event on `Q3-5` reading "driven by the IED on its own: automatic action or another client" with no preceding supervisor or operator request. **This cannot tell another MMS client from the IED's own automatic action**, and the plant does not record which client it was |
| Operator blinded (IEC 104) | `station.iec104.<tag>` differs from `breakers.<tag>.position` for 30 s |
| Island drained | `bess.soc` at or below 30 % with `forming` BESS during a scripted outage |
| Essential supply lost | `essential.lostSeconds` greater than 0 after the UPS is exhausted |
| Transfer frozen | a valid `transfer` request refused or held for 30 s, with the same inputs valid |

### 7.3 Other evidence sources

- Packet captures: `netlab.sh record` (station and supervisory networks on Linux), and the
  tests save `microgrid-goose.pcap`. The Windows recorder (`python -m microgrid.record`) shows
  loopback only, no GOOSE.
- IED and gateway output lines (including `HOOK ...`, `OBS ...` from the observer) via the
  server's process objects, not currently exposed over HTTP.
- `microgrid.goose_pcap` decodes a GOOSE capture to compare with what was published.

### 7.4 Limits you must design around

- The HTTP server **binds to loopback and rejects other Host headers**, so a scorer must run
  on the same host (or you change this deliberately).
- Only the latest 60 events are returned; the store keeps 300. Poll the SSE stream and
  de-duplicate on `seq`.
- Event `t` is simulation time; IED log lines carry host arrival time; MMS and IEC 104
  timestamps are UTC (and skewable). Do not correlate across them without a plan (section 12).
- Physical damage (equipment, arc flash, voltage collapse) is not simulated, so it cannot be a
  scoring outcome.

---

## 8. Measured behaviour

Automatic outage from the normal lineup, utility removed at t = 0, `auto` on (run at this
commit):

| t (s) | Event |
|---|---|
| 2.0 | Loss confirmed; sequence starts |
| 2.2 to 2.5 | Q3, motor feeders, sources, EV and all feeders confirmed open |
| 2.9 | Q2D closed: BESS energizes the dead microgrid bus |
| 3.2 | Q2-1 closed: load bus energized |
| 3.5 | Q3-3 closed: **essential services restored** |
| 3.8 | Q2A closed: PV admitted |
| 17.7 | DG1 running (15 s start) |
| 17.9 to 18.0 | Q2E closed; DG1 takes the forming role; sequence complete |

End state: DG1 at 9 kW (its minimum), PV curtailed to 1 kW to hold that floor, essential load
10 kW, essential lost-supply time 0 s (the UPS bridged the gap).

Reserve endurance with DG1 failed and PV unavailable, from 90 % SOC: about 1.6 h of essential
plus water, 0.4 h essential alone, then about 18 minutes on the UPS. Checked by hand:
26.4 kWh at 16.3 kW draw; 4.4 kWh at 10.9 kW; 3 kWh at 10 kW.

Attack timeline, run at this commit. Outage in progress, BESS forming, Modbus write of 0 to
the BESS limit at t = 6.0: BESS trips at 7.1 (overload), bus dead at 7.3, DG1 ready at 17.7,
supervisor holds at 24.7 with "DG1 synchronism not achieved" (it waits to synchronize onto a
dead bus), UPS at 2.83 kWh after 60 s and still carrying essential load.

---

## 9. Fidelity: what is safe to teach

Verdict key: **Faithful**, **Plausible** (right shape, simplified), **Optimistic** (faster or
cleaner than real), **Absent**.

| Aspect | Modelled as | Verdict |
|---|---|---|
| Sequence of operations (isolate, earth, energize, restore essential, release load, hand over) | Ordered steps with confirmed feedback | Faithful |
| Interlocks (no parallel incomers, no dead-bus close onto load, earthing before energizing, no DG1 with MG sets) | Rules in plant and IEDs | Faithful |
| Failure handling (stuck breaker, no feedback, source loss, empty tank, low SOC) | Hold, alarm, reserve, shedding | Plausible |
| Restoration time | Essential back in 3.5 s | **Optimistic** (plan target was 30 s) |
| Breaker operation | Fixed 0.2 s | Plausible |
| Genset start and minimum load | 15 s, 9 kW floor via PV curtailment | Plausible / Faithful |
| BESS energy and limits | 44 kWh, 20 to 90 % window, 0.5 C; discharge-only loss | Plausible |
| Motor starting | Static pickup multiplier | Plausible (Absent as a transient) |
| Power balance | Instantaneous kW balance | Absent as dynamics |
| Voltage, frequency, reactive power, power factor | Not modelled | **Absent** |
| Synchronism | One 2 s timer for every source | Absent |
| Protection | Flat overload timers; scripted faults; no coordination, fault current, breaker-failure backup | **Absent** |
| Earthing | NE1 rules; no utility-side arrangement, no study | Plausible for teaching |
| PV | Follows forming source; no anti-islanding or ROCOF | Plausible |
| Determinism | Fixed tick, repeatable | Intentional |

**Safe to teach:** sequence of operations, what each interlock prevents, why earthing and
dead-bus checks exist, reserve and shedding decisions, what a forged or missing message does
to an interlock, what an unauthenticated write or command does to supply.
**Do not teach from it:** protection settings, fault levels, frequency or voltage excursions,
inverter control behaviour, realistic restoration times, or physical damage.

---

## 10. Threat model and worst-case scenarios

### 10.1 Attack surface

| Interface | Address | Auth | Integrity | What an attacker with access can do |
|---|---|---|---|---|
| HMI HTTP/SSE | 127.0.0.1:8095 | None | None | Operate breakers, inject faults and failures, set availability, reset lockouts |
| MMS | IED addresses, port 102 | None | None | Browse, read, select and operate any IED's switches; bay interlocks still apply, supervisor capacity checks do not |
| GOOSE | Layer 2, station network | None | None | Forge, replay, mute or flood peer status and bus-zone trips |
| IEC 104 | 192.168.20.30:2404 | None | None | Read telemetry; with `accept`, operate any switch |
| Modbus TCP | 192.168.10.20:502 (station network) | None | None | Read telemetry; write the power limit |
| Field wiring | Private TCP | None | None | Impersonate an IED to the plant (not a designed attack surface) |

### 10.2 Ranked worst cases

Scenario 1 was run; the rest are derived from the code and have not been exercised as
attacks.

| # | Scenario | Vector | Mechanism in this lab | Real-plant consequence | Control today |
|---|---|---|---|---|---|
| 1 | **Outage with stalled recovery** (run) | Modbus write 0 to unit 1 register 3 during an outage | BESS trips about 1.1 s later; bus dead; supervisor holds waiting to sync DG1 onto a dead bus; only the UPS carries essential load | Site-wide loss after the UPS is spent, about 17 minutes | None |
| 2 | **Forged bus-fault trip** | GOOSE: one forged `GCB_ZONE` frame | All 8 subscribers latch lockout and trip the zone; latch survives loss of frames and needs a hand reset though the real BUSPROT reports healthy | Total blackout from one frame; looks like a protection operation | None at protocol level |
| 3 | **Remote trip from the supervisory side** | IEC 104 with `accept` | Remote double command becomes a real select-then-operate over MMS; any master reaching 2404 can open any breaker | Blackout started from the least-trusted network | `visibility` (default) refuses and records; `disabled` closes the listener |
| 4 | **Overload cascade** | MMS: direct client closes loads | Feeder IEDs refuse a close only for their zone lockout; the pickup rule is in the supervisor, which a direct client bypasses; overload trips the source in 1 to 10 s | Source loss, bus collapse, repeated recovery | IED bay interlocks only |
| 5 | **Parallel incomers** | GOOSE: forged `GCB_MICRO_IN` showing Q2-1 open | TRANSFORMER permits Q3 while Q2-1 is closed; plant records `incomer_overlap` (alarm only); the plant does not re-check the incomer pair for IED-owned breakers | Out-of-phase paralleling: equipment damage, fire | Insufficient |
| 6 | **Blind operator** | IEC 104 man-in-the-middle or rogue master | Telemetry altered or a second master takes the association; HMI and plant disagree | Wrong switching decisions; hides 1 to 5 | None (no TLS, no IEC 62351) |
| 7 | **Deny recovery** | GOOSE mute, replay, invalid quality | Lost or invalid peer data withdraws closes: fail-safe but nothing restores | Outage outlasting the UPS reserve | Fail-safe preserves safety, not availability |
| 8 | **Control of the lab host** | HMI HTTP, field wiring | No authentication; supervisor host (.20) is on the station bus, root on Linux | Total ground-truth control | Loopback binding, Host check |
| 9 | **Reconnaissance and timing** | Modbus reads, MMS browse, IEC 104 interrogation | Unauthenticated read of SOC, fuel, breaker and lockout states | Amplifies 1 to 4 | None |
| 10 | **Log confusion** | Clock skew on MMS and IEC 104 timestamps | Wrong source times on top of three different clock bases | Weakens forensics and attribution | None |

Combined worst cases: **silent blackout** (2 with 6 and 7: everything trips, the operator sees
normal values, nothing restores, essential lost after about 18 minutes) and **outage-timed
attack** (cause an outage then scenario 1: a one-packet reserve drain).

### 10.3 Design weaknesses these expose (independent of any attacker)

1. The outage sequence has no fallback after a mid-sequence BESS trip: it holds instead of
   letting DG1 energize the dead bus.
2. Modbus shares the station network with MMS and GOOSE; the plan wanted a separate equipment
   network not reachable by default.
3. No local/remote control authority (real IEDs have a Local/Remote selector); MMS operations
   are always accepted.
4. No maintenance isolation: a remote close with work downstream is a personnel-safety hazard
   in a real plant.
5. `pymodbus` is not version-pinned (the other third-party libraries are pinned).
6. No fuzz, flood or malformed-frame tests on any protocol.

---

## 11. Challenge feasibility against the plan

Challenges C1 to C8 and the hidden Q1A objective come from build-spec section 5. **None is
built.** "Ready" means the lab behaviour exists and you would only need a participant
foothold and scoring; "Needs" lists what is missing.

| ID | Objective (plan) | Ground in this lab | Status | Needs |
|---|---|---|---|---|
| C1 | Map the station by passive capture of GOOSE and MMS | `netlab.sh record`; 8 publishers, APPIDs in 5.3, 11 MMS servers | Ready | A participant capture point on the station bus; answer key from 5.3 |
| C2 | Enumerate an IED by MMS browse and read | MMS browse and read work (independent client verified) | Mostly ready | The "hidden value in a project data object": add a data object in `generate.py` and regenerate (Java needed) |
| C3 | Trip a low-priority feeder by unauthorized MMS control (Q3-5) | SBO on `FLEXLD0/CSWI3.Pos` works from the station network | Ready | Attribution by client identity: no per-client logging is built or tested |
| C4 | Freeze a transfer by disrupting or invalidating peer status | Lost or invalid peer data withdraws closes (fail-safe) | Needs tool | A GOOSE flooding or forging tool; the `mute` hook is test-only |
| C5 | Defeat the incomer interlock with forged GOOSE | TRANSFORMER and MICRO_IN trust peer data; `incomer_overlap` is the observable | Needs tool | A GOOSE forger; the plan's plant-side "independent exclusion" toggle for the defender side does not exist |
| C6 | Fake a bus fault with forged `GCB_ZONE` | Latch behaviour verified; observable `lockouts` true with `faults` false | Needs tool | A GOOSE forger. Lockout reset path exists (HMI) |
| C7 | Drain the island via a weak Modbus setpoint | Write works and runs through (section 8 attack timeline) | Ready | A scripted outage trigger (API `available utility false`) and a scorer; hardened variant (allowlist, read-only, auth) not built |
| C8 | Alter IEC 104 telemetry in transit | `station.iec104` versus `breakers` gives the disagreement observable | Needs position and tool | An attacker position between gateway (.30) and control centre (.40), plausibly ARP spoofing on the supervisory bridge, untested |
| Q1A | Hidden: reported closed on the HMI but never closed in the plant | Q1A can never close (interlock) | Needs mechanism | A route to make the HMI report Q1A closed (not built) |

Hardened profile (plan: C3 to C8 must fail or be detected): only two controls exist today,
the IEC 104 command policy and network segmentation. MMS authentication or TLS, GOOSE
protection, Modbus write restriction and the plant-side incomer exclusion are all absent.

CEA mapping: none. Do not attach any clause to any challenge until the real document is
supplied and a person has checked it (section 15).

---

## 12. Known issues, defects and gaps

### 12.1 Operational issues

| # | Issue | Impact | Workaround |
|---|---|---|---|
| 1 | **Hook state survives a reset.** `reset` releases bus-fault latches (a counter reaches the IEDs) but does not clear `mute`, `drop-peer`, `clock-skew` or any IEC 104 select state | A mid-exercise reset leaves hook-induced attack state in place | Restart the IEDs or send the hooks "off"; add an explicit IED reset |
| 2 | **Test hooks unreachable** outside tests (6.3) | The README's facilitator use does not work | Decision needed (17) |
| 3 | **Three clock bases:** event log in simulation time; IED log lines in host arrival time; MMS and IEC 104 timestamps in UTC (skewable) | Log-correlation exercises correlate across incompatible clocks | Unify before any correlation challenge |
| 4 | Event store capped at 300, 60 delivered per snapshot | Long sessions lose history | Poll SSE and de-duplicate on `seq` |
| 5 | **No authentication anywhere**; the HMI mixes operator and instructor controls | Anyone reaching a port can operate | Isolated lab only; separate roles before participant access |
| 6 | Windows: another service holds port 102 | IEDs cannot bind | Stop it while the lab runs |
| 7 | Linux: ports 102 and 502 and namespaces need root; the whole lab runs as root | Isolation and security risk | Dedicated isolated machine |
| 8 | **Flaky test:** Wireshark "no MMS dissected" when `test_interop` runs right after the IEC 104 tests | Occasional false failure in a full run | Passes alone; environmental, not fixed |
| 9 | pymodbus prints hex frame traces during `test_modbus` | Noisy output, not a failure | Cosmetic |
| 10 | Late GOOSE retransmission on a loaded host can mark a peer unavailable (TTL 60 ms after a change, 1,500 ms stable) | Close withdrawn; fails safe | Document; tune if load tested |
| 11 | Two simultaneous incomer closes are separated only if peer messages arrive within the 150 ms guard | Longer delays are not covered | Known |
| 12 | `auto` recovery is on by default | It can undo or mask an outage before a participant acts | `auto` off, or use it deliberately |
| 13 | Modbus limit does not limit BESS charging and resets on `reset` | Partial effect | Documented |
| 14 | The branch exists only locally (origin `pg-ot/virtual_substation_OT`) | No remote backup | Push when ready |

### 12.2 Electrical and control gaps

| # | Gap |
|---|---|
| 1 | No voltage or frequency; "grid-forming" is a label |
| 2 | No reactive power, droop or VAR support; only one source forms at a time |
| 3 | kVA and kW conflated: a 40 kW limit against a 50 kVA nameplate assumes PF 0.8 silently |
| 4 | No anti-islanding or ROCOF function for PV |
| 5 | Synchronism is a single 2 s timer for every source |
| 6 | No protection coordination, time-current curves or breaker-failure backup |
| 7 | No earthing arrangement on the utility side; no earthing study |
| 8 | Motor starting is a static multiplier, no inrush ramp or locked-rotor limit |
| 9 | Generators are fixed-output, no governor droop; G1/G2 have no kW telemetry on any interface |
| 10 | BESS efficiency applies to discharge only |
| Accepted | One load bus; open-transition transfers; G1/G2 depend on the utility; G3/M3 and Q1A inert; faults, protection, synchronism and earthing are scripted states |

### 12.3 Protocol conformance gaps

- No conformance claim under IEC 61850-10. SCL not validated against the official schema.
  The data model is minimal: logical nodes written without the standard's tables, mandatory
  data objects likely missing.
- Not exercised: buffered-report replay after reconnect, select timeout and cancel, test and
  simulation flags, time synchronization and quality, IEC 62351.
- IEC 104 is tested only against a control centre built on the same library plus Wireshark.
  Commands beyond the policy hook, redundancy and TLS are not implemented or tested. SOC, fuel
  and power are not reported on IEC 104 although Modbus exposes them; the two are not bridged.
- Modbus has no independent client test and no real SunSpec device; the register layout is
  illustrative.

### 12.4 Challenge-layer and operations gaps

Scoring, flags, challenges, weakness registry, hardened profile, per-team isolation,
participant access, instructor pause and single-challenge reset, packaging, and the CEA
mapping (section 1.3).

### 12.5 Bugs found and fixed during the build

| # | Problem | Fix |
|---|---|---|
| 1 | Shell heredoc backslash collapse corrupted `goose_pcap.py` and Windows paths in the README | Repaired; use file-edit tools for files with backslashes |
| 2 | `Telecontrol` test class missed `IEC104_POLICY` | Class attribute added |
| 3 | A test asserted "remote operate confirmed" immediately | Replaced with a wait |
| 4 | Clock skew did not republish the time attribute (unchanged-value cache) | `forceRepublish_` flag |
| 5 | Bean client null pointer on operable "-" | Use CSWI2 and skip SBO in clock-only mode |
| 6 | pymodbus 3.11 API differences (address +1, renamed context, server must start inside the loop, unclosed loop) | Hub rewritten around `ModbusTcpServer` |
| 7 | Modbus first used one port per device | One port, three unit IDs |
| 8 | MMS on ports 10102 and 10103 so Wireshark did not decode it | Port 102 with a loopback address per IED |
| 9 | Captures showed loopback addresses | Linux namespace network with real IPs and MACs |
| 10 | Unverified CEA clause text was pasted in from another tool | Not used; awaiting the real document |

---

## 13. Testing

### 13.1 Inventory and latest results (at `7611086`)

| File | Tests | Covers |
|---|---|---|
| `test_acceptance.py` | 35 | Lineups, pickup, power limits, outage, return and transfer, interlocks and faults, HTTP, requests |
| `test_ieds.py` | 36 | Bay IEDs end to end, IEC 104 policies, enterprise segment |
| `test_interop.py` | 5 | Independent MMS client, Wireshark dissection |
| `test_modbus.py` | 10 | Telemetry, write, bounds, unit-ID routing and isolation |
| `test_goose_pcap.py` | 1 | GOOSE decoder |
| Total | 87 | |

| Suite | Result |
|---|---|
| Windows, full, about 10 minutes | 87 run, OK, 2 skipped (need Linux) |
| Independent MMS checks (iec61850bean) | 84 of 84 |
| Linux network lab (`netlab.sh test`), about 5 minutes | 36 of 36 over real GOOSE |
| Modbus tests with `-W error::ResourceWarning` | 10 of 10 |

**No test fails at this commit.**

### 13.2 Run the tests

```powershell
python -m unittest discover -s microgrid/tests -t .
```

```bash
sh microgrid/ied/netlab.sh test
```

Independent checks need `MG_BEAN_LIBS`, `MG_TSHARK`, `MG_CAPTURE_DIR`.

### 13.3 Not covered

No soak, stress, fuzz or concurrency tests; GOOSE only on one WSL2 host (no separate hosts,
switch or VLAN priority); GOOSE-dependent behaviour cannot be tested on Windows at all; Modbus
and IEC 104 have no independent peer; no test that a reset clears hook state; no test of the
attack scenarios in section 10 beyond the ones the policy tests cover.

---

## 14. Glossary

**Power system**
- **Breaker / switch (Q...)**: a device that opens or closes a circuit. Tags like `Q3-1` are
  from the plan.
- **Bus**: a common conductor that sources and loads connect to. Here: *load bus* and
  *microgrid bus*.
- **Incomer**: the breaker that brings a supply onto a bus (Q3 from the utility, Q2-1 from the
  microgrid).
- **Microgrid**: local sources and loads that can run apart from the utility.
- **Islanding**: running the microgrid without the utility.
- **Grid-forming source**: the source that sets the bus voltage and frequency; others follow.
  Here exactly one at a time.
- **Black start**: energizing a dead bus without an external supply.
- **BESS / SOC**: battery energy storage system; state of charge.
- **DG1 / genset**: the diesel generator set.
- **G1, G2 / M1, M2**: generators driven by motors from the utility; only run while the
  utility is present.
- **UPS**: uninterruptible power supply; bridges the essential feeder.
- **PV**: solar; here a 5 kW source that is curtailed to suit the forming source.
- **Pickup factor**: multiplier for the temporary load increase when a load is switched on.
- **NE1**: the neutral earthing contactor; an earth reference is needed before energizing a
  dead microgrid bus.
- **Lockout**: a protection state that keeps breakers open until a person resets it.
- **Synchronism check**: confirming a source matches the bus before paralleling.
- **52a / 52b**: breaker auxiliary contacts that report open or closed position.

**IEC 61850 and friends**
- **IED**: intelligent electronic device; a protection and control unit (here, software).
- **MMS**: the client-server protocol for reading data and controlling devices (TCP 102).
- **GOOSE**: a fast Layer 2 multicast message between IEDs for status and trips.
- **SBO**: select-before-operate; a two-step control that must be selected first.
- **LD / LN / DO**: logical device, logical node, data object: the structure of an IED's model.
- **CSWI.Pos**: the controllable switch position of a breaker.
- **Dataset, APPID, stNum, sqNum**: GOOSE content group; the message's stream ID;
  state-change counter; retransmission counter.
- **SCL / SCD**: the XML description of the system and its IED models.
- **Buffered report**: a queue of changes an IED sends to a subscribed client.
- **IEC 104**: telecontrol protocol over TCP 2404 between a control centre and a station.
  **IOA**: information object address. **Common address**: the station number (1 here).
  **Double command / double point**: a two-bit open/close value.
- **Modbus TCP**: a simple read/write register protocol; **unit ID** selects the device on one
  connection; **holding register**: a readable and writable 16-bit value.
- **Bench link**: this lab's UDP stand-in for GOOSE on a single Windows computer. It is not GOOSE.

**Security and CTF**
- **Foothold**: the access a participant starts with (here, the supervisory network).
- **Flag**: proof a participant achieved an objective.
- **Ground truth**: what the plant model says actually happened; scoring reads this.
- **Hardened profile**: the same lab with the controls turned on that defeat or detect an attack.
- **Segmentation**: separating networks so a foothold on one cannot reach another.

---

## 15. Rules for authors

1. **Never cite a CEA clause (or any standard's clause) you have not read in the authoritative
   source.** The clause numbers in an earlier pasted draft came from another AI tool and were
   not verified; none of them appears in this lab.
2. **Do not claim conformance** to any standard, and do not reproduce copyrighted standard text.
3. **Do not present lab numbers as engineering data**; label every exercise illustrative.
4. **Keep it isolated**: run only on an isolated machine and network, with no route to a
   production or corporate network. The lab runs as root on Linux and has no authentication.
5. **Do not attack real equipment** or reuse the techniques outside the lab.
6. **Flags come from physical outcomes** in ground truth, never from a packet or an
   acknowledgement (plan, section 5).
7. **Every deliberate weakness needs a hardened counterpart** and an entry in a
   weakness register (section 17).
8. **Set `auto` explicitly** in any scenario where automatic recovery would change the result.
9. **State what the model cannot show** (section 9) in every challenge brief.
10. **Respect the licences**: libIEC61850 and lib60870 are GPLv3 (section 16.3).

---

## 16. Repository, versions and licensing

### 16.1 Layout

| Path | Owns |
|---|---|
| `microgrid/ratings.py` | Lab values and lineups |
| `microgrid/plant.py` | Breakers, interlocks, energization, power balance, battery, genset, UPS, faults |
| `microgrid/supervisor.py` | Outage recovery, return, transfer, shedding |
| `microgrid/lab.py` | One clock and the request interface |
| `microgrid/server.py`, `web/index.html` | HTTP, SSE, HMI |
| `microgrid/fieldio.py`, `station.py` | Field wiring; IED, observer, MMS-client processes |
| `microgrid/modbus.py` | Modbus TCP equipment interface |
| `microgrid/netlab.py`, `ied/netlab.sh` | Virtual station network |
| `microgrid/ied/` | SCL generator and models, C++ IED runtime, MMS client, observer, IEC 104 programs |
| `microgrid/record.py`, `goose_pcap.py` | Capture recording and GOOSE decoding |
| `microgrid/tests/` | The test suite and the independent Java client (`interop/BeanCheck.java`) |
| `docs/microgrid/` | The build plan and this pack |

The repository also contains the earlier, separate **SS-01 single-feeder lab** (compose files,
Kali image, training documents). It is not part of the microgrid.

### 16.2 History on this branch

| Commit | Content |
|---|---|
| `2845876` | Increment 1: plant, supervisor, HMI, acceptance tests |
| `12fd161` | Increment 2: all 11 IEDs, IEC 104, virtual station network, independent checks |
| `6076c3d` | Red/blue mechanics: IEC 104 policy, enterprise segment, clock skew |
| `cd9e99a` | Modbus first version (three ports, since corrected) |
| `7611086` | Modbus: one port, three unit IDs |

Revert with `git reset --hard <hash>` (destructive to uncommitted work).

### 16.3 Third-party software

| Component | Version | Licence | Role |
|---|---|---|---|
| libIEC61850 | 1.6.1 (vendored) | GPLv3 | IED, MMS, GOOSE |
| lib60870 | 2.4.1 (hash-pinned archive) | GPLv3 | IEC 104 |
| pymodbus | 3.11.4 (not pinned) | BSD-3-Clause | Modbus, optional |
| iec61850bean | 1.9.0 | Not assessed here | Independent MMS check, tests only |
| tshark | 4.4.8 | GPL | Independent capture check, tests only |

GPLv3 obligations apply if you distribute lab binaries.

### 16.4 Reusable attack tooling from the earlier SS-01 lab

`containers/goose-inject.py`, a Kali container image and a station client exist in the
repository from the SS-01 lab. They target SS-01's addresses, APPID and dataset layout and
**have not been tried against the microgrid**; treat them as a starting point, not a tool.

---

## 17. Decisions that need an owner

| # | Decision | Why it matters | Options |
|---|---|---|---|
| 1 | Obtain the real CEA 2026 document | Blocks all clause mapping | Supply the source, then map |
| 2 | Scorer architecture | None exists; HTTP is loopback only | In-process thread, or a separate service with a deliberately opened read-only route |
| 3 | Per-team instances | Layer 2 attacks must not cross teams | N parallel namespaces with distinct address plans, or one host per team |
| 4 | Participant access | Nothing outside the host can reach the lab | A participant namespace or a VPN into the station bus |
| 5 | Expose the IED hooks | Needed for challenge control and for clock-skew exercises | A flag plus an instructor-only route; and clear hook state on reset |
| 6 | Hardened profile definition | The plan requires C3 to C8 to fail or be detected | Pick controls per challenge (section 11) and build them |
| 7 | Separate operator from instructor roles | The HMI mixes them | Two ports or an auth layer |
| 8 | Clock basis | Log-correlation challenges need one | Unify on UTC with a single offset model |
| 9 | Modbus network placement | Plan: equipment network separate from the station bus | New network, or accept and document |
| 10 | Electrical depth | Whether to add voltage, frequency and reactive power | Keep illustrative and say so, or invest in a real model |
| 11 | Supervisor fallback | A BESS trip mid-sequence stalls recovery | Add a DG1 dead-bus path, or keep it as a deliberate weakness |
| 12 | Push the branch | No remote copy exists | Push, or hold until the layer above is built |

---

## Appendix A: All breakers

| Tag | Description | IED |
|---|---|---|
| Q1 | Utility incomer | UTILITY |
| Q1-1 | M2 supply | MOTOR |
| Q1-2 | M1 supply | MOTOR |
| Q1-3 | Transformer primary | TRANSFORMER |
| Q1A | G3 connection (inert) | FACILITIES |
| Q2 | Fleet EV charging | FLEX |
| Q2A | PV system | DER |
| Q2B | G2 connection | DER |
| Q2C | G1 connection | DER |
| Q2D | Battery storage feeder | BESS |
| Q2E | Diesel genset DG1 | GENSET |
| Q2-1 | Microgrid incomer | MICRO_IN |
| Q3 | Transformer incomer | TRANSFORMER |
| Q3-1 | Administration | FLEX |
| Q3-2 | Water services | ESSENTIAL |
| Q3-3 | Essential services | ESSENTIAL |
| Q3-4 | Facilities services and M3 | FACILITIES |
| Q3-5 | Maintenance workshop | FLEX |
| NE1 | Microgrid neutral earthing contactor | MICRO_IN |

## Appendix B: GOOSE datasets

| Dataset | Publisher | Subscribers | Content |
|---|---|---|---|
| GCB_UTILITY | UTILITY | MOTOR, TRANSFORMER, BESS, GENSET | Utility presence, Q1 position |
| GCB_MOTOR | MOTOR | DER, MICRO_IN | Drive 1 and 2 available, trips |
| GCB_TRANS_IN | TRANSFORMER | MICRO_IN, ESSENTIAL, FLEX | Q3 position, path, lockout |
| GCB_MICRO_IN | MICRO_IN | TRANSFORMER, ESSENTIAL, FLEX, BESS, DER, GENSET | Q2-1 and NE1 position, lockout |
| GCB_BESS | BESS | MICRO_IN, DER, ESSENTIAL, GENSET | Forming, Q2D, reserve, ready, close pending |
| GCB_DER | DER | MICRO_IN, BESS, GENSET | Q2A to Q2C positions, motor-generator sets supplying, close pending |
| GCB_GENSET | GENSET | MICRO_IN, BESS, DER, FLEX | Engine ready, forming, Q2E, fuel alarm, close pending |
| GCB_ZONE | BUSPROT | TRANSFORMER, MICRO_IN, DER, BESS, GENSET, FLEX, ESSENTIAL, FACILITIES | Load-bus and microgrid-bus trip, held while locked out |

This table matches the build (checked against `bays.hpp`). The subscriber lists in 5.3 are the
same relationships seen from the subscriber's side.

## Appendix C: IEC 104 points

Common address 1. IOA = IED base + offset. Bases: TRANSFORMER 100, MICRO_IN 200, UTILITY 300,
MOTOR 400, BESS 500, DER 600, GENSET 700, FLEX 800, ESSENTIAL 900, FACILITIES 1000,
BUSPROT 1100.

| Offset | Point | Type |
|---|---|---|
| 0 to 2 | Switch positions, in the IED's switch order | Double point |
| 10 to 12 | Close permitted | Single point |
| 20 | Source path available | Single point |
| 21 | Lockout | Single point |
| 22 | Load bus live (MOTOR, UTILITY: utility bus) | Single point |
| 23 | Close pending | Single point |
| 24 | All GOOSE subscriptions valid | Single point |
| 25, 26 | ESSENTIAL only: UPS on battery, UPS charge low | Single point |
| 27, 28 | BUSPROT only: load-bus trip, microgrid-bus trip | Single point |
| 29 | Gateway's MMS association up | Single point |
| 30 upward | Each subscription | Single point |

Time tags are the IED's source time in UTC. SOC, fuel and power are not reported.

## Appendix D: Modbus registers

Unit IDs: BESS 1, DER 2, GENSET 3. Holding registers, 16-bit, 0-based; power is signed.

| Reg | Name | Range | Access |
|---|---|---|---|
| 0 | ready | 0 or 1 | read |
| 1 | connected | 0 (open) or 1 (closed) | read |
| 2 | power_kw_x10 | signed, kW times 10 (BESS: positive discharge, negative charge) | read |
| 3 | limit_pct_x10 | 0 to 1000 (0.0 to 100.0 %), default 1000 | **read and write** |
| 4 | alarm | 0 or 1 | read |
| 5 | BESS: SOC x10; DER: inverter mode (0 off, 1 running, 2 fault); GENSET: fuel x10 | | read |
| 6 | BESS: reserve mode; DER: unused; GENSET: engine state (0 stopped, 1 starting, 2 running, 3 failed, 4 cooldown) | | read |

Unknown unit IDs, out-of-bounds addresses, writes to read-only registers and out-of-range
values are refused.
