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
| 1 | **Plant `reset` does not reset IED processes.** `Lab.reset` resets only plant and supervisor. IED-local state (BUSPROT latches, muted publishers, dropped subscriptions, clock skew, IEC 104 select state) survives | A facilitator reset mid-exercise leaves attack state in place | Restart the whole server today; needs an explicit "reset IEDs" path |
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

1. Make reset complete (issue 1) and decide the clock basis (issue 2): both are small and
   silent failures in a CTF are worse than documented limits.
2. Obtain the real CEA 2026 document, then map clauses to mechanisms.
3. Build the per-team instance and participant access path, then scoring and flags, then the
   weakness registry, then challenges.
4. Decide whether to deepen the electrical model (voltage, frequency, reactive power) or keep
   it illustrative and say so on every interface.
5. Push the branch once the user is ready; add a soak/stress test before any shared use.
