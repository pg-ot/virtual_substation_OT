# Virtual microgrid lab: architecture, implementation and status

Snapshot of branch `feature/microgrid-increment-1` at commit `7611086` (4 December 2026).
Nothing on this branch has been pushed. Read this together with
[build-spec-v0.2.md](build-spec-v0.2.md) (the plan) and
[../../microgrid/README.md](../../microgrid/README.md) (how to run it).

Everything here is a fictional, illustrative training model. It makes no claim of
IEC 61850, IEC 60870-5-104, Modbus or IEC 62443 conformance and holds no real equipment data.

---

## 1. Purpose and where it stands

The lab is a testbed for later red-team / blue-team challenges about CEA cyber-security
awareness. The infrastructure (plant model, IEDs, protocols, virtual network) is built.
The challenge layer is not started, by decision: "lets complete the infra first".

| Layer | State |
|---|---|
| Plant model and supervisor (electrical process, sequences) | Built and tested |
| 11 logical IEDs with real IEC 61850 MMS and GOOSE | Built and tested |
| IEC 60870-5-104 gateway and control centre | Built and tested (limited, see 8.3) |
| Modbus TCP for BESS, DER, GENSET | Built and tested (limited, see 8.4) |
| Virtual station network (Linux namespaces, real Layer 2 GOOSE) | Built and tested on WSL2 only |
| HMI | Built, minimal, no authentication |
| Red/blue teaching hooks (IEC 104 policy, flat network, clock skew) | Built and tested |
| CTF layer: scoring, flags, challenges C1 to C8, per-team instances | **Not started** |
| CEA clause mapping | **Blocked**: the real CEA 2026 document has not been supplied |

## 2. Architecture

### 2.1 Process model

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

There is one Python process holding the plant, the supervisor, the HMI server, the field
wiring server and the Modbus hub. Every IED, the MMS adapter, the observer, the IEC 104
gateway and the control centre are separate C++ processes started by `station.py`.

### 2.2 Components

| Component | File | Role |
|---|---|---|
| Ratings | `ratings.py` | All lab values (kW, kWh, timers) and the two starting lineups (`normal`, `legacy`) |
| Plant | `plant.py` (708 lines) | Authoritative breaker position; interlocks; energization; active-power balance; BESS, DG1, UPS, PV; faults; power limits |
| Supervisor | `supervisor.py` | Generator-based sequences: outage recovery, return to utility, transfer, shedding. Any failed feedback holds the sequence; no automatic fallback |
| Lab | `lab.py` | Plant plus supervisor on one clock; request interface (`reset`, scenario and operator requests) |
| Server | `server.py` | HTTP API, server-sent events, HMI page, CLI flags. Loopback only |
| Field I/O | `fieldio.py` | TCP stand-in for auxiliary contacts and trip/close coils between plant and IEDs; 100 ms input frames |
| Station | `station.py` | Starts the IEDs, adapter, observer, gateway, control centre; mediates MMS operate requests |
| IED runtime | `ied/src/ied.cpp`, `bays.hpp`, `peer.cpp` | One program for every bay: MMS server, SBO, buffered reports, GOOSE publish/subscribe, local close permissives |
| MMS adapter | `ied/src/adapter.cpp`, `mms_client.hpp` | Station-side MMS client used by Python |
| IEC 104 | `ied/src/gateway104.cpp`, `control104.cpp` | Gateway (MMS client + 104 server) and controlling station |
| Observer | `ied/src/observer.cpp` | Passive second GOOSE subscriber, used to cross-check publishers |
| SCL | `ied/scl/generate.py`, `microgrid.scd`, `ied/models/*.cfg` | Generated models, committed |
| Network lab | `netlab.py`, `ied/netlab.sh` | One Linux network namespace, MAC and IP per device |
| Modbus | `modbus.py` | Single Modbus TCP server (pymodbus), unit IDs BESS=1, DER=2, GENSET=3 |
| Recording | `record.py`, `goose_pcap.py` | MMS and IEC 104 capture on loopback (Windows/Linux); GOOSE decoder to compare captures with records |
| HMI | `web/index.html` (201 lines) | 18-breaker single-line view, event log, scenario controls, station, IEC 104 and Modbus panels |

Size at this commit: about 5,900 lines across the Python, C++ and HTML sources listed above
(plant 708, IED runtime 764, gateway 340, tests about 1,300). libIEC61850 1.6.1 (GPLv3) is
vendored; lib60870 2.4.1 (GPLv3) is a hash-pinned archive.

### 2.3 Electrical model

- 18 breakers plus the neutral earthing contactor NE1 (not one of the 18). Single load bus,
  separate microgrid bus, joined by incomer Q2-1; utility side through Q1/Q3.
- Sources: utility via transformer (40 kW model limit), motor-generator sets G1/G2 (14 kW
  each, only while the utility supplies their drives), PV (5 kW), BESS (22 kW continuous,
  26.4 kW short term, 44 kWh), diesel genset DG1 (30 kW, 33 kW short term, 100 L fuel),
  UPS (3 kWh) on the essential feeder.
- Loads: Q3-3 essential 10 kW, Q3-2 water 5 kW, Q3-1 administration 7.5 kW, Q3-4 facilities
  3 kW, Q3-5 workshop 6 kW, Q2 EV charging 5 kW, each with a pickup factor.
- Discrete energized states plus an active-power (kW) balance. **No voltage, frequency,
  reactive power, fault current or inverter dynamics** (section 8.1).
- Time advances only through `step()`; scenarios are deterministic and can run faster than
  real time (not with IEDs: they force 1x).
- Measured in the model: with DG1 failed and PV unavailable from 90 % SOC, about 1.6 h of
  essential plus water, 0.4 h essential alone, then about 18 minutes on the UPS.
- The microgrid itself (topology, control logic, measured behaviour and an accuracy
  assessment) is described in section 12.

### 2.4 IED layer (IEC 61850)

- 11 logical IEDs, one program, generated models: UTILITY, MOTOR, TRANSFORMER, MICRO_IN,
  BESS, DER, GENSET, FLEX, ESSENTIAL, FACILITIES, BUSPROT. All 18 breakers and NE1 belong
  to an IED.
- Eight GOOSE publishers (UTILITY, MOTOR, TRANSFORMER, MICRO_IN, BESS, DER, GENSET,
  BUSPROT). FLEX, ESSENTIAL and FACILITIES only subscribe.
- MMS: select-before-operate with enhanced security, buffered reports with general
  interrogation, interlocked close refused, direct operate refused, status write refused.
- Interlocks (see README "Interlock behaviour"): motor feeder, source close (equipment
  ready, no lockout, NE1 on dead bus, scripted synchronism on live bus, DG1 never parallels
  the motor-generator sets), incomer close with a 150 ms intent guard (two simultaneous
  requests cannot both proceed), lost or invalid peer data withdraws a close but never
  opens a closed breaker.
- Bus protection: BUSPROT alone sees bus faults, latches the zone, publishes GCB_ZONE;
  subscribers trip their own breakers in that zone. Reset is by hand over the private field
  wiring. If BUSPROT is down, a bus fault is not cleared (alarm only).
- Test hooks (`--test-hooks`): mute a publisher, drop a subscription, `clock-skew <ms>`.

### 2.5 Networks and addresses

| Network | Subnet | Carries |
|---|---|---|
| Station | 192.168.10.0/24 | MMS (port 102) and GOOSE. IEDs .11 to .22 (UTILITY .11, MOTOR .12, TRANSFORMER .13, MICRO_IN .14, BESS .15, DER .16, GENSET .17, FLEX .18, ESSENTIAL .19, FACILITIES .21, BUSPROT .22). Supervisor, plant, HMI and Modbus bind at .20. Gateway .30 |
| Supervisory | 192.168.20.0/24 | IEC 104 only: gateway .30 (port 2404), control centre .40, enterprise probe .50 |
| Field | 192.168.30.0/24 | Private plant-to-IED wiring, never on the station bus |

MAC addresses are `02:00:c0:a8:<network>:<host>`. GOOSE multicast `01:0C:CD:01:00:xx`.
On Windows (single computer) the IEDs listen on 127.0.0.2 to 127.0.0.12 port 102 and the
peer link is a UDP bench link that is **not GOOSE**.

### 2.6 Protocol summary

| Protocol | Where | Implementation | Verified against |
|---|---|---|---|
| IEC 61850 MMS | Supervisor and gateway to each IED, port 102 | libIEC61850 1.6.1 | iec61850bean 1.9.0 (84 checks), tshark 4.4.8 |
| IEC 61850 GOOSE | IED to IED | libIEC61850, Layer 2, Linux only | tshark, own decoder, observer cross-check |
| IEC 60870-5-104 | Gateway to control centre, port 2404 | lib60870 2.4.1 | tshark dissection only; the peer uses the same library |
| Modbus TCP | One server, port 502, units 1/2/3 | pymodbus 3.11.4 | pymodbus's own client only |
| Field wiring | Plant to IED | Private TCP text protocol | Own tests |
| HTTP/SSE | HMI | Python standard library | Own tests |

### 2.7 Red/blue teaching mechanics

| Mechanism | Absent | Present |
|---|---|---|
| `--iec104-policy` | `accept`: a remote master can open/close a switch (forwarded as real SBO over MMS; IED interlocks still apply) | `visibility` (default): refused and recorded; `disabled`: listener never opens |
| `--flat` | Enterprise namespace also wired onto the station network | Segmented (default): enterprise reaches only the IEC 104 gateway |
| `clock-skew` hook | None | One IED reports wrong source time over MMS and IEC 104, never in GOOSE |
| Modbus power limit | None | Register 3 write curtails BESS, DER or GENSET in dispatch |

## 3. Build-spec increments

| Increment | Spec content | Status |
|---|---|---|
| 1 | Python plant, 18-breaker HMI, delayed/failed feedback, BESS/DG1/UPS | Done (`2845876`) |
| 2 | TRANSFORMER and MICRO_IN IEDs with GOOSE and MMS | Done (`12fd161`), expanded to all 11 IEDs |
| 3 | Remaining IEDs, BUSPROT, supervisor | Done (phases 1 to 4 within `12fd161`) |
| 4 | Scoring, reset, challenges C1 to C5 | **Not started** (deferred by decision) |
| 5 | Modbus, IEC 104, challenges C6 to C8, packaging | Modbus and IEC 104 done (`cd9e99a`, `7611086`); challenges and packaging **not started** |
| Added | Red/blue mechanics (not in the spec) | Done (`6076c3d`) |

## 4. Commit history on this branch

| Commit | Content |
|---|---|
| `2845876` | Increment 1: plant, supervisor, HMI, acceptance tests |
| `12fd161` | Increment 2: IEDs, IEC 104, virtual station network, independent checks |
| `6076c3d` | Red/blue mechanics: IEC 104 policy, enterprise segment, clock skew |
| `cd9e99a` | Modbus TCP, first version (three ports, since corrected) |
| `7611086` | Modbus corrected to one port, three unit IDs |

Revert to any checkpoint with `git reset --hard <hash>`. Not pushed.

## 5. Tests

### 5.1 Inventory

| File | Tests | Covers |
|---|---|---|
| `test_acceptance.py` | 35 | Lineups, pickup table, power limits, outage, return and transfer, interlocks and faults, HTTP, request validation |
| `test_ieds.py` | 36 | Bay IEDs end to end, telecontrol (IEC 104), telecontrol accept policy, enterprise segment |
| `test_interop.py` | 5 | Independent MMS client (iec61850bean), Wireshark dissection |
| `test_modbus.py` | 10 | Modbus telemetry, write, bounds, unit-ID routing and isolation |
| `test_goose_pcap.py` | 1 | GOOSE decoder against the repository capture |
| Total | 87 | |

### 5.2 Latest results (at `7611086`)

| Suite | Result |
|---|---|
| Windows, full (`unittest discover`), about 10 min | 87 run, OK, 2 skipped (they need the Linux network) |
| Independent MMS checks (iec61850bean) | 84 of 84 |
| Linux virtual station network (`netlab.sh test`), about 5 min | 36 of 36 over real GOOSE |
| `test_modbus` with `-W error::ResourceWarning` | 10 of 10 |

**There is no failing test at this commit.**

### 5.3 What the tests do not cover

- No soak, stress, fuzz or concurrency test (many MMS clients, malformed Modbus/104 frames,
  HTTP load).
- No test of GOOSE on anything but one WSL2 host (no separate hosts, switch, VLAN priority).
- GOOSE-dependent behaviour cannot be tested on Windows at all (UDP bench link).
- Modbus and IEC 104 have only same-library or same-vendor-library peers (section 8).
- No test that a plant `reset` clears IED-process state (it does not, section 7).

## 6. Bugs found and fixed during the build

| # | Problem | Fix |
|---|---|---|
| 1 | Heredoc backslash collapse corrupted `goose_pcap.py` and README Windows paths | Repaired with the Edit tool and byte-level scripts; avoid heredocs for files with backslashes |
| 2 | `Telecontrol` test class copied methods but not `IEC104_POLICY` | Class attribute added to Telecontrol and EnterpriseSegment |
| 3 | Test asserted "REMOTE OPERATE confirmed" immediately | Replaced with a `wait(...)` poll |
| 4 | Clock skew did not republish the time attribute (unchanged-value cache) | `forceRepublish_` flag cleared in `publishModel` |
| 5 | BeanCheck null-pointer on operable "-" | Use CSWI2; skip SBO exercise in clock-only mode |
| 6 | pymodbus: PDU address arrives +1; `ModbusSlaveContext` renamed `ModbusDeviceContext`; server must be built inside a running loop; `StartTcpServer` is single-server global; unclosed loop warning | Hub rewritten around `ModbusTcpServer` constructed in a coroutine, loop closed in `close()` |
| 7 | Modbus first design used one port per device (502/503/504) | Redesigned to one port, unit IDs (`7611086`) |
| 8 | Earlier mistake: IED MMS ports 10102/10103 so Wireshark did not decode | Moved to port 102 with per-IED loopback addresses |
| 9 | Earlier mistake: loopback addresses shown in captures | Added the Linux namespace network with real IPs and MACs |
| 10 | Pasted CEA clause citations were unverified (from another AI tool) | Not used; CEA mapping waits for the real document |

## 7. Known issues, defects and operational problems

| # | Issue | Impact | Workaround / fix |
|---|---|---|---|
| 1 | **Plant `reset` does not clear all IED-process state.** Bus-fault latches do release (the plant raises a hand-reset counter on every reset and the IEDs see it in their field inputs, `plant.py` `zone_resets`, `fieldio.py`). But the test-hook state held inside each IED (muted publisher, dropped subscription, `clock-skew`) and any IEC 104 select state are not touched by `Lab.reset`. *Correction: an earlier version of this row, and my earlier gap assessment, said the BUSPROT latches also survive. That was wrong.* | A facilitator reset mid-exercise leaves hook-induced attack state in place | Restart the IEDs, or send the hooks "off"; needs an explicit "reset IEDs" path |
| 2 | **Three clock bases.** `plant.events` use simulation time; IED process lines use host arrival time; MMS/IEC 104 stamps use UTC (skewable) | Log-correlation exercises correlate across incompatible clocks | Unify before building that challenge |
| 3 | Event log capped at 300 entries (`del self.events[:-300]`) | Long sessions lose history | Raise the cap or persist |
| 4 | **No authentication anywhere** (HMI, MMS, Modbus, IEC 104); HMI mixes operator and instructor controls | Anyone reaching a port can operate | Acceptable only on an isolated lab; separate roles before participant access |
| 5 | **Windows: port 102 is held by another service** | IEDs cannot bind | Stop the service while the lab runs, restart afterwards |
| 6 | Linux needs root for ports 102 and 502 and for network namespaces; the whole lab then runs as root | Security and isolation risk | Run on an isolated machine; `MG_MMS_PORT`, `--modbus-port` for development |
| 7 | **Flaky test**: Wireshark "no MMS dissected" when `test_interop` runs right after Telecontrol | Occasional false failure in a full run | Passes in isolation; environmental. Not fixed |
| 8 | pymodbus prints hex frame traces to stdout during `test_modbus` after the unknown-unit test | Noisy test output, not a failure | Cosmetic; could silence pymodbus logging |
| 9 | Late GOOSE retransmission on a loaded host can briefly mark a peer unavailable (TTL 60 ms after change, 1,500 ms stable) | Close withdrawn; fails safe | Document; tune if load testing is added |
| 10 | Two simultaneous incomer closes are excluded only if peer messages arrive within the 150 ms guard | Longer delays are not covered | Known, documented |
| 11 | `auto` supervisor recovery is on by default | Auto-recovery can undo or mask a red-team outage | Tests set `auto=False`; challenge scenarios must too |
| 12 | Modbus power limit does not limit BESS charging, resets to 100 % on `reset` | Partial effect | Documented behaviour |
| 13 | Windows needs a Visual Studio 2019 Build Tools cmake path; IED tests need about 80 s real time and are skipped if not built | Setup friction | Documented |
| 14 | Branch `feature/microgrid-increment-1` exists only locally (origin is `pg-ot/virtual_substation_OT`) | No remote backup | Push when the user decides |

## 8. Gaps

### 8.1 Electrical and control

The model is a discrete-state active-power simulator, not a power-system model.

| # | Gap |
|---|---|
| 1 | No voltage or frequency; "grid-forming" is a label |
| 2 | No reactive power, droop or VAR support; only one source forms at a time |
| 3 | kVA and kW conflated: 40 kW against a 50 kVA nameplate silently assumes PF 0.8; no PF anywhere |
| 4 | No anti-islanding or ROCOF function for PV |
| 5 | Synchronism is one 2 s timer for all sources; no voltage, angle or slip, and no distinction between inverter and rotating machine |
| 6 | No protection coordination, time-current curves or breaker-failure backup; flat overload timers (10 s above continuous, 1 s above short-term) |
| 7 | No earthing arrangement on the utility side; NE1 only on the microgrid bus; no earthing study |
| 8 | Motor starting is a static pickup multiplier, no inrush ramp or locked-rotor limit |
| 9 | Generators are fixed-output (14 kW per G1/G2), no governor droop or partial loading; G1/G2 have no kW telemetry on any interface |
| 10 | BESS efficiency 0.92 on discharge only; charging lossless |
| Accepted in the spec | One load bus; open-transition transfers; G1/G2 depend on the utility; G3/M3 and Q1A inert; faults, protection, synchronism and earthing are scripted states |

### 8.2 Protocol conformance (IEC 61850)

- No conformance claim under IEC 61850-10. SCL not validated against the official schema.
- Data model minimal: logical nodes written without the standard's tables; mandatory data
  objects likely missing.
- Not exercised: buffered-report replay after reconnect, select timeout and cancel,
  test/simulation flags, time synchronization and quality, IEC 62351.

### 8.3 IEC 104

- Tested only against a control centre on the same lib60870 plus Wireshark dissection.
- Commands, redundancy and TLS not implemented or tested beyond the policy hook.
- Measurements (SOC, fuel, power) not reported upstream, although Modbus now exposes them;
  the two interfaces are not bridged and can diverge.

### 8.4 Modbus

- Tested only with pymodbus's own client; no independent client, no real SunSpec device.
- Register layout is illustrative and SunSpec-inspired, not a SunSpec model.
- No authentication (as in real Modbus). Only register 3 (power limit) is writable.

### 8.5 CTF and operations (spec section 5, all missing)

| Gap | Detail |
|---|---|
| Scoring and flags | No scorer; no flag is ever issued. Spec requires flags only from observed physical outcome, per team and per reset |
| Challenges C1 to C8 | None built; no GOOSE-forging tool |
| Deliberate-weakness registry | Not created (weakness, challenge, hardened setting) |
| Hardened profile | Not defined; C3 to C8 must fail or be detected under it |
| Per-team isolation | One lab instance on fixed ports and addresses; no way to launch N copies |
| Participant access | The virtual network is internal to one Linux host; no path for real participant machines |
| Instructor controls | Only full plant reset; no pause, single-challenge reset or ground-truth log reader |
| Packaging | No per-team instance, replayable suite or recorded-versions bundle (Increment 5) |
| CEA mapping | Blocked on the real document; earlier clause citations were unverified |

## 9. Licensing and provenance

- libIEC61850 1.6.1 (GPLv3), vendored. lib60870 2.4.1 (GPLv3), archive hash-pinned
  (SHA-256 `d5708b98...c36c3a`, checked by CMake). Distribution of lab binaries carries GPLv3
  obligations.
- pymodbus 3.11.4 (BSD-3-Clause), optional, the only non-standard-library Python dependency.
- iec61850bean 1.9.0 and tshark 4.4.8 are used only as independent checkers.

## 10. How to run (quick reference)

```powershell
python -m microgrid.server                          # plant, supervisor, HMI on :8095, no IEDs
python -m microgrid.server --ieds bench --iec104    # Windows: IEDs, bench link, IEC 104
python -m microgrid.server --modbus --modbus-port 15502
python -m unittest discover -s microgrid/tests -t .
```

```bash
sh microgrid/ied/netlab.sh serve [--flat] [--iec104-policy accept|disabled] [--modbus]
sh microgrid/ied/netlab.sh test
sh microgrid/ied/netlab.sh record
```

Independent checks need `MG_BEAN_LIBS`, `MG_TSHARK` and `MG_CAPTURE_DIR`.

## 11. Recommended next steps

1. Make reset complete for IED hook state (issue 1) and decide the clock basis (issue 2):
   both are small and silent failures in a CTF are worse than documented limits.
2. Obtain the real CEA 2026 document, then map clauses to mechanisms.
3. Build the per-team instance and participant access path, then scoring and flags, then the
   weakness registry, then challenges.
4. Decide whether to deepen the electrical model (voltage, frequency, reactive power) or keep
   it illustrative and say so on every interface.
5. Push the branch once the user is ready; add a soak/stress test before any shared use.

---

## 12. The microgrid: setup, control logic and simulation accuracy

Source of truth: `ratings.py`, `plant.py`, `supervisor.py`. Figures below were read from the
code and, where stated, measured by running the model at this commit.

### 12.1 Setup

**Topology.** A 415 V, 50 Hz fictional site (the voltage and frequency are stated in the
spec only; the model has no voltage or frequency variable). Two buses joined by one incomer:

```
 Utility -- Q1 --+-- Q1-1 -- M2 -- G2 --Q2B--+
                 +-- Q1-2 -- M1 -- G1 --Q2C--+
                 +-- Q1-3 -- Transformer -- Q3 --+-- LOAD BUS -- Q3-1 admin, Q3-2 water,
                                                 |               Q3-3 essential (UPS), Q3-4 facilities,
                                                 |               Q3-5 workshop
                                   Q2-1 (incomer)+
                                                 |
                                         MICROGRID BUS -- Q2 EV, Q2A PV, Q2B G2, Q2C G1,
                                                          Q2D BESS, Q2E DG1, NE1 earthing, (Q1A G3: inert)
```

Q3 and Q2-1 must never both be closed (one bus, two possible sources).

**Normal lineup** (closed): Q1, Q1-1, Q1-2, Q1-3, Q3, Q2A, Q2B, Q2C, Q2D, Q3-1 to Q3-5, NE1.
Open: Q2-1, Q2E, Q2, Q1A. The load bus runs from the transformer; the microgrid bus runs from
G1+G2 with PV, and the BESS follows. A `legacy` lineup reproduces the original HTML
simulator's start state.

| Source | Rating | Notes |
|---|---|---|
| Transformer | 40 kW limit | A capacity limit on the load bus, not a source model |
| G1, G2 (motor-generator sets) | 14 kW each | Exist only while the utility drives M1/M2 |
| PV | 5 kW | Follows the forming source; curtailed, never forming |
| BESS | 22 kW continuous, 26.4 kW short term, 44 kWh | SOC ceiling 90 %, black-start minimum 30 %, cut-off 20 %, charge 11 kW, efficiency 0.92 on discharge |
| DG1 | 30 kW continuous, 33 kW short term, 15 kW largest step, minimum 9 kW | 100 L fuel, 0.3 L/kWh, start 15 s, cooldown 30 s |
| UPS | 3 kWh, 2 kW recharge | Feeds the essential feeder only |

| Load | Running kW | Pickup factor | Shed order (first = lowest priority) |
|---|---|---|---|
| Q3-3 Essential | 10.0 | 1.0 | never shed |
| Q3-2 Water | 5.0 | 1.5 | 5th |
| Q3-1 Administration | 7.5 | 1.2 | 4th |
| Q3-4 Facilities and M3 | 3.0 | 1.5 | 3rd |
| Q3-5 Workshop | 6.0 | 1.5 | 2nd |
| Q2 EV charging | 5.0 | 1.0 | 1st |

Total load-bus demand in the normal lineup is 31.5 kW (against the 40 kW transformer limit
and 28 kW of motor-generator output, which is why the motor-generator sets cannot carry the
whole load bus).

Timing constants: breaker travel 0.2 s, feedback deadline 2 s, outage confirmation 2 s,
utility must be healthy 60 s before return, synchronism 2 s, overload trip 10 s above
continuous or 1 s above short term, bus fault must clear within 1.5 s or it is an alarm.

### 12.2 Control logic

**Grid-forming role.** Exactly one source forms the microgrid bus: `MG` (G1/G2 while the
utility drives them), `DG1` or `BESS`. Priority in `_update_forming`: motor-generator sets
win while any is producing; otherwise a connected forming source keeps the role; a following
inverter takes over from a lost genset; loss of the utility-driven sets with nothing else
connected leaves the bus dead. The BESS never takes over from the motor-generator sets on its
own (a documented choice). DG1 and the motor-generator sets are never paralleled.

**Power balance (`_dispatch`, every tick).**
- BESS forming: PV supplies up to load plus charge demand; the BESS covers the rest.
- DG1 or MG forming: the BESS charges (up to 11 kW, only while SOC < 90 %) from whatever
  capacity is left; PV is curtailed so DG1 never runs below 9 kW; the source carries the rest.
- SOC and UPS energy are integrated every tick; DG1 fuel burns at 0.3 L per kWh; an empty tank
  fails and trips DG1; SOC at or below 20 % trips Q2D.
- Overload: output above the forming source's continuous rating for 10 s, or above its
  short-term rating for 1 s, trips that source's breaker(s).

**Close permissives (`close_block`)**, the rules both the plant and the IEDs implement:
- Incomers: Q3 needs Q2-1 confirmed open, a healthy transformer path, a dead load bus and
  connected load within 40 kW. Q2-1 needs Q3 confirmed open, a live microgrid, a dead load
  bus, NE1 closed, and the pickup rule for every feeder already closed.
- Sources: dead-bus close needs NE1 closed, no feeder or EV load connected through the bus,
  and for the BESS SOC at or above 30 %. Live-bus close needs the 2 s synchronism check. DG1
  and the motor-generator sets exclude each other. G1/G2 need their drive running.
- Loads: pickup rule (below). On BESS reserve (SOC at or below 30 %) only essential may close.
- Q1A can never close. NE1 cannot open while the microgrid bus is live.

**Pickup rule.** Closing a load (or energizing several at once) is refused if
present load plus the sum of running kW times pickup factor exceeds the forming source's
short-term rating, if present plus running exceeds its continuous rating, or if the pickup
exceeds the source's largest step (DG1 only: 15 kW).

**Supervisor sequences** (generators, one step per tick, any failed feedback holds the
sequence; no automatic fallback):
- *Outage* (starts automatically 2 s after confirmed utility loss with `auto` on): isolate
  incomers, motor feeders, sources, EV and all feeders and confirm both buses dead; close NE1
  and start DG1; black-start the bus with the BESS (if SOC is at least 30 %) or wait for DG1
  (UPS carries essential load meanwhile; hold if neither is available); close Q2-1; restore
  essential only; admit PV; then wait for DG1, pass the synchronism check, close Q2E and hand
  DG1 the forming role (if DG1 fails the BESS keeps forming and an alarm is raised). Remaining
  loads are released by the operator, as in the spec.
- *Return to utility*: needs 60 s of healthy utility. Close Q1-3, open Q2-1, open feeders,
  close Q3, restore feeders by priority, open Q2 and Q2E, restart the motor-generator sets
  through their synchronism check, reconnect BESS and PV, stop DG1.
- *Transfer* between Q3 and Q2-1: checked for capacity before anything opens, then open one
  incomer, wait for a dead bus, close the other (open transition).
- *Shedding*: when output exceeds the forming rating, or the BESS is on reserve, one load is
  opened at a time in shed order and its feedback awaited.

**Faults and mechanisms.** Bus faults in `load_bus` or `micro_bus` and a transformer fault are
scripted states. Without BUSPROT the plant trips the zone and locks it out itself; with BUSPROT
the IED must see it and publish `GCB_ZONE`, otherwise the fault stays uncleared. Lockouts
reset by hand, only after the fault is cleared and every zone breaker is confirmed open. A
breaker can be set to a delay, to stick, or to stop in the intermediate position. Motor trips
open the matching generator breaker; a BESS inverter trip opens Q2D.

### 12.3 Measured behaviour (run at this commit)

Automatic outage from the normal lineup, utility removed at t = 0, `auto` on:

| t (s) | Event |
|---|---|
| 2.0 | Loss confirmed, sequence starts |
| 2.2 to 2.5 | Q3, motor feeders, sources, EV and all feeders confirmed open |
| 2.9 | Q2D closed: BESS energizes the dead microgrid bus |
| 3.2 | Q2-1 closed: load bus energized |
| 3.5 | Q3-3 closed: **essential services restored** |
| 3.8 | Q2A closed: PV admitted |
| 17.7 | DG1 running (15 s start) |
| 17.9 to 18.0 | Q2E closed, DG1 takes the forming role, sequence complete |

At the end: DG1 supplies 9 kW (its minimum), PV is curtailed to 1 kW to hold that floor,
essential load is 10 kW, essential lost-supply time is 0 s (the UPS bridged the 3.5 s gap and
is back at 3.0 kWh), BESS idle at 90 % SOC.

Reserve arithmetic, checked by hand against the model: from 90 % SOC, 60 % of 44 kWh is
26.4 kWh; essential plus water is 15 kW, 16.3 kW from the battery after 0.92 efficiency, so
about 1.6 h; then 4.4 kWh down to the 20 % cut-off at 10.9 kW is about 0.4 h; then the UPS at
10 kW for 3 kWh is 18 minutes. These match the README and the `Outage` acceptance tests.

Spec acceptance rows covered by named tests in `test_acceptance.py`: healthy outage
(`test_sequence_with_healthy_bess_and_dg1`), DG1 start failure holding essential plus water
(`test_dg1_start_failure_bess_holds_essential_and_water`), low-SOC black start
(`test_low_bess_dg1_black_start`), pickup rejections (`PickupTable`), dead-bus close with
feeders connected and with NE1 open (`InterlocksAndFaults`), drive trip opening Q2C
(`test_drive_trip_opens_generator_breaker`), plus return, transfer, failed-breaker and
delayed-feedback cases.

### 12.4 Accuracy of the simulated operations

Verdict key: **Faithful** (behaviour matches practice at the level shown), **Plausible**
(right shape, simplified), **Optimistic** (faster or cleaner than real equipment),
**Absent** (not modelled).

| Aspect | How it is modelled | Real-world comparison | Verdict |
|---|---|---|---|
| Sequence of operations (isolate, earth, energize, restore essential, release load, hand over) | Ordered steps, each waits for confirmed feedback | Matches a standard islanding and black-start procedure | Faithful |
| Interlocks (never parallel two incomers, no dead-bus close onto connected load, earthing before energizing, no DG1 with MG sets) | Rules in plant and IEDs, tested | Same intent as real mechanical and electrical interlocking | Faithful |
| Failure handling (stuck breaker, no feedback, source loss, empty tank, low SOC) | Hold, alarm, reserve behaviour, shedding | Right responses; real systems add more alarms and retries | Plausible |
| Load restoration time | Essential back in 3.5 s | Real BESS black start, breaker closing and UPS transfer take longer (seconds to tens of seconds); spec target was 30 s | **Optimistic** |
| Breaker operation | Fixed 0.2 s travel, 2 s feedback timeout | Real breakers 50 to 100 ms close/open, with spring charging and anti-pump logic | Plausible |
| Genset start | 15 s then ready, 30 s cooldown | Typical 8 to 15 s start and several minutes cooldown | Plausible |
| Genset minimum load | 9 kW floor by curtailing PV | Real wet-stacking guidance is about 30 % load; the floor logic is right | Faithful |
| BESS energy and limits | 44 kWh, 20 to 90 % window, 22 kW (0.5 C), 0.92 discharge efficiency, lossless charge | Window and C-rate realistic; one-way efficiency is not | Plausible |
| Pickup and motor starting | Static multiplier per load, step limit for DG1 | Real starting current is a time-varying transient with voltage dip | Plausible (Absent as a transient) |
| Power balance | Instantaneous active-power balance | Real systems balance frequency and voltage dynamically over cycles to seconds | Absent as dynamics |
| Voltage, frequency, reactive power, power factor | Not modelled | Central to real microgrid control and to inverter/genset sharing | **Absent** |
| Synchronism | One 2 s timer for every source | Real check of voltage, phase angle, slip | Absent |
| Protection | Flat overload timers; faults are scripted; no coordination, no fault current, no breaker-failure | Real protection is current- and time-graded | **Absent** |
| Earthing | NE1 contactor with rules; no utility-side arrangement | Earthing in islanded and grid modes needs a study | Plausible for teaching, not for engineering |
| PV behaviour | Follows the forming source, curtailed to keep DG1 at floor and BESS under 90 % | Right logic; no ROCOF/anti-islanding trip, no irradiance variation | Plausible |
| Fuel and energy accounting | Linear 0.3 L/kWh; UPS energy has no conversion loss | Fuel use per kWh rises at low load; UPS has losses | Plausible |
| Determinism | Fixed 0.1 s tick, repeatable, up to 600x without IEDs | Real systems are non-deterministic | Intentional (good for exercises) |

**Overall.** Switching logic, interlocks, sequencing and energy bookkeeping are credible and
well tested for a training model. The continuous electrical behaviour (voltage, frequency,
reactive power, protection grading, starting transients) is not simulated at all, so the model
can show what operations happen and in what order, but not how well the electrical system
would ride through them. Timing is optimistic. Treat every number as illustrative; none is
equipment data, and none should be used as engineering evidence.

### 12.5 What this implies for exercises

- Safe to teach: sequence of operations, what each interlock prevents, why earthing and
  dead-bus checks exist, reserve and shedding decisions, and what a forged or missing message
  does to an interlock.
- Do not teach from it: protection settings, fault levels, frequency or voltage excursions,
  inverter control behaviour, or realistic restoration times.
- Any challenge that depends on timing (for example "block a transfer for 30 s") must account
  for the 3.5 s optimistic restoration and for `auto` recovery, which can undo an outage
  before the participant acts; scenarios should set `auto=False` or exploit it deliberately.

---

## 13. Worst-case cyber scenarios: network vectors and protocols

Assessment of what a network attacker could do to this lab, ranked by impact. Scenario 1
was run against the model at `a2f91c5`; the others are derived from reading the code, the
README and the spec, and have not been exercised as attack tests. The lab is an
authorised training environment; these are the cases its exercises and its hardened
profile are meant to address.

### 13.1 Attack surface

| Interface | Address | Authentication | Integrity | What an attacker with access can do |
|---|---|---|---|---|
| HMI HTTP/SSE | 127.0.0.1:8095 | None | None | Operate breakers, inject faults and breaker failures, set availability, reset lockouts |
| MMS | IED addresses, port 102 | None | None | Browse, read, select and operate any IED's switches; bay interlocks still apply, supervisor capacity checks do not |
| GOOSE | Layer 2, station network | None | None (no signature) | Forge, replay, mute or flood peer status and bus-zone trips |
| IEC 104 | 192.168.20.30:2404 | None | None | Read telemetry; with `--iec104-policy accept`, operate any switch |
| Modbus TCP | 192.168.10.20:502 (station network) | None | None | Read telemetry; write the power limit on BESS, DER, GENSET |
| Field wiring | Private TCP (192.168.30.0/24 or loopback) | None | None | Impersonate an IED to the plant (not a designed attack surface) |

### 13.2 Ranked scenarios

| # | Scenario | Vector | Mechanism in this lab | Real-plant consequence | Control today |
|---|---|---|---|---|---|
| 1 | **Outage with stalled recovery** (run) | Modbus write 0 to register 3, unit 1 (BESS), during a utility outage | Forming rating drops to 0; the BESS trips about 1.1 s later and the bus goes dead. The supervisor holds with "DG1 synchronism not achieved" because it waits to synchronize DG1 onto a dead bus. Only the UPS carries essential load (2.83 kWh left after 60 s) | Site-wide loss once the UPS is spent, about 17 minutes | None; write accepted and read back |
| 2 | **Forged bus-fault trip** | GOOSE: one forged `GCB_ZONE` frame | All 8 subscribers latch lockout and trip every breaker in the zone; latch survives loss of further frames and holds until hand reset even though the real BUSPROT reports healthy | Total blackout from one frame; operator sees a protection operation with no fault | None at protocol level; only cross-checking against plant state |
| 3 | **Remote trip from the supervisory side** | IEC 104 with `accept` policy | Remote double command is forwarded as real select-then-operate over MMS: any master reaching port 2404 can open Q3, Q2-1, Q2D, Q2E | Blackout started from the least-trusted network without touching the station network | Policy `visibility` (default) refuses and records; `disabled` closes the listener |
| 4 | **Overload cascade** | MMS: direct client closes loads | Feeder IEDs refuse a close only for their zone lockout; the capacity and pickup rule is in the supervisor, which a direct MMS client bypasses. Closing loads onto a forming BESS or DG1 overloads it; it trips after 1 s above short-term or 10 s above continuous | Source loss, bus collapse, repeated recovery attempts | IED bay interlocks only; no capacity check at the IED |
| 5 | **Parallel incomers** | GOOSE: forged `GCB_MICRO_IN` showing Q2-1 open | TRANSFORMER accepts the peer data and permits Q3 while Q2-1 is closed; the plant records `incomer_overlap` (alarm only). For IED-owned breakers the plant does not re-check the incomer pair | Out-of-phase paralleling of utility and microgrid: equipment damage, fire | Insufficient; the plant-side exclusion named in the spec is not active for IED-owned breakers |
| 6 | **Blind operator** | IEC 104 man-in-the-middle or rogue master | Telemetry altered, or a second master takes the association; HMI and plant disagree | Wrong switching decisions; hides scenarios 1 to 5 | No integrity protection (no TLS, no IEC 62351) |
| 7 | **Deny recovery** | GOOSE mute, replay or invalid-quality frames | Lost or invalid peer data withdraws closes: fails safe, but transfers and restoration never complete | Outage outlasting the 17 to 18 minute UPS reserve | Fail-safe design preserves safety, not availability |
| 8 | **Control of the lab host** | HMI HTTP; field wiring | HMI has no authentication and injects faults, breaker failures, availability; field wiring accepts any client that speaks it; supervisor host (.20) sits on the station bus, root on Linux | Host compromise gives total ground-truth control | Loopback binding and a Host-header check only |
| 9 | **Reconnaissance and timing** | Modbus reads, MMS browse, IEC 104 interrogation | Unauthenticated read of SOC, fuel, breaker and lockout states lets an attacker time scenarios 1 to 4 for low reserve | Amplifies other scenarios | None |
| 10 | **Log confusion** | Clock skew on MMS and IEC 104 timestamps | Wrong source times; the lab already has three clock bases (issue 2) | Weakens forensics and attribution | None |

### 13.3 Combined worst cases

- **Silent blackout.** Scenario 2 (forged zone trip), plus 6 (false telemetry), plus 7
  (blocked restoration): everything trips, the operator sees normal values, nothing restores.
  Essential load is lost when the UPS is spent, about 18 minutes.
- **Outage-timed attack.** Wait for or cause a utility outage, then scenario 1: a one-packet
  reserve drain.

### 13.4 Design issues exposed by this analysis

| # | Issue |
|---|---|
| 1 | The outage sequence has no fallback after a mid-sequence BESS trip: it holds instead of letting DG1 energize the dead bus. Any BESS trip in that window stalls recovery, attack or not |
| 2 | Modbus is bound to the station network (192.168.10.20) beside MMS and GOOSE. The spec wanted a separate equipment network not reachable by default |
| 3 | No local/remote control authority: real IEDs have a Local/Remote selector; here MMS operations are always accepted |
| 4 | No maintenance isolation: a remote close with work downstream is a personnel-safety hazard in a real plant |
| 5 | `pymodbus` is not version-pinned in the install instructions, unlike the hash-pinned lib60870 (supply chain) |
| 6 | No fuzz, flood or malformed-frame tests on any of the four protocols |

### 13.5 What the model cannot show

Equipment damage, arc flash, voltage or frequency collapse, and protection mal-operation are
not simulated (section 12.4). Scenarios 4 and 5 end in an alarm or a trip in the model, not
in the physical harm they would cause in a real plant. The lab can demonstrate the cyber
cause and the loss of supply, but not the electrical damage.
