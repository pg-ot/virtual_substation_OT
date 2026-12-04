# Virtual microgrid training and CTF lab
## Build specification · Revision 0.2 (draft)

**Purpose:** An isolated, fictional OT security training and capture-the-flag lab.
**Not:** A facility design, protection study or standards-conformance claim.
**Baseline:** Revision 0.1, the 17-breaker HTML simulator and the protection and control philosophy.
Where this revision differs from them, this revision applies. Anything not changed here
(plant contract, SCL workflow, MMS behaviour, licensing) carries over from Revision 0.1.

All ratings and times below are **illustrative lab values**. They are configurable and
have not been validated against equipment data.

## 1. What changed

| Gap in 0.1 | Resolution in 0.2 |
|---|---|
| No independent long-duration source | Diesel genset DG1 on the microgrid bus through new breaker Q2E |
| Essential loads go dark during transfer | UPS downstream of Q3-3; automatic restoration of the essential tier |
| Battery tight, no energy figure | kWh, SOC limits and endurance target defined |
| Motor starting unchecked | Pickup factor per load; pickup check before every close |
| No island earthing | Earthing contactor NE1 with a one-earth-reference interlock |
| No voltage levels | 415 V, three-phase, 50 Hz throughout |
| kVA and kW mixed | Model balances kW; kVA derived at 0.85 power factor |
| PV surplus undefined | Curtailment rules |
| Motor trip had no GOOSE path | New dataset GCB_MOTOR |
| Bus protection had no owner | New logical IED BUSPROT and dataset GCB_ZONE |
| HTML black start picks up all feeders | Dead-bus source close rejected while load feeders are closed |
| Two different starting lineups | One engineering normal lineup; legacy lineup is a named scenario |

### Accepted lab limitations
- One common load bus. A load-bus fault drops all feeders; the UPS holds essential load only.
- Open transition both ways. The UPS hides the interruption from essential load only.
- G1/M1 and G2/M2 depend on the utility. They are charging and alternate-path equipment, not backup.
- G3/M3 and Q1A stay for diagram fidelity and as an inhibited CTF target.
- Protection, faults, synchronism and earthing are scripted states, not electrical calculations.

## 2. Electrical basis

| Item | Lab value |
|---|---|
| System | 415 V, 3-phase, 50 Hz |
| Transformer (Q1-3 to Q3) | 415/415 V Dyn11 isolation transformer, 50 kVA, 40 kW model limit |
| G1, G2 | 14 kW each, utility-driven |
| PV | 5 kW |
| BESS | 22 kW (30 kVA inverter), 44 kWh, short-term 120 % for 10 s |
| BESS SOC | Normal ceiling 90 %, black-start minimum 30 %, discharge cut-off 20 %, discharge efficiency 0.92 |
| DG1 (new) | 30 kW, short-term 33 kW, largest step 15 kW, minimum loading 9 kW |
| DG1 fuel | 100 L, 0.3 L/kWh (flat approximation), ready 15 s after start |
| UPS (new) | 12 kW, 3 kWh usable, recharge limited to 2 kW |
| Island endurance target | 8 h on DG1; at least 1.5 h on BESS alone for essential plus water (model: about 1.6 h to the 30 % reserve, then 0.4 h essential only) |

### Loads

| Breaker | Load | Running kW | Pickup factor | Starter | Priority |
|---|---|---|---|---|---|
| Q3-3 | Essential services (behind UPS) | 10 | 1.0 | UPS ramp | 1 |
| Q3-2 | Water services | 5 | 1.5 | Soft starter | 2 |
| Q3-1 | Administration | 7.5 | 1.2 | None | 3 |
| Q3-4 | Facilities and M3 | 3 | 1.5 | Soft starter | 4 |
| Q3-5 | Maintenance workshop | 6 | 1.5 | None | 5 |
| Q2 | Fleet EV (microgrid bus) | 5 | 1.0 | Charger ramp | 6 |

**Pickup rule.** Before closing a load, or before Q2-1 energizes feeders already closed,
both must hold for the grid-forming source:

1. `present load + (running kW × pickup factor) <= short-term rating`
2. `present load + running kW <= continuous rating`

On DG1 the pickup step `running kW × pickup factor` must also not exceed 15 kW.
PV and non-forming sources are not credited toward pickup. UPS recharge counts as load.
Shedding order is the reverse of priority: EV, workshop, facilities, administration, water.

## 3. Breakers and logical IEDs

18 breakers (17 from 0.1 plus Q2E) and one earthing contactor.

| Logical IED | Equipment | Notes |
|---|---|---|
| UTILITY | Q1 | |
| MOTOR | Q1-1, Q1-2 | Publishes drive availability |
| TRANSFORMER | Q1-3, Q3 | |
| DER | Q2A, Q2B, Q2C | |
| BESS | Q2D | |
| GENSET (new) | Q2E | Engine state, fuel, synchronism permissive |
| MICRO_IN | Q2-1, NE1 | |
| FLEX | Q2, Q3-1, Q3-5 | |
| ESSENTIAL | Q3-2, Q3-3 | Also reports UPS state |
| FACILITIES | Q1A, Q3-4 | Q1A close inhibited |
| BUSPROT (new) | none | Owns load-bus and microgrid-bus fault zones |

### Bus zones

| Zone | Breakers tripped and locked out |
|---|---|
| Load bus | Q3, Q2-1, Q3-1 to Q3-5 |
| Microgrid bus | Q2-1, Q2, Q2A, Q2B, Q2C, Q2D, Q2E |

Lockouts are reset by hand at each bay. BUSPROT trips by GOOSE. This is a deliberate exception to direct local tripping, chosen to
create observable station-bus traffic. Each affected IED latches its own lockout, which
survives loss of further messages. Stale GCB_ZONE data withdraws close permissives.

### GOOSE matrix

| Dataset | Publisher | Subscribers | Content |
|---|---|---|---|
| GCB_UTILITY | UTILITY | MOTOR, TRANSFORMER, BESS, GENSET | Utility presence, Q1 position |
| GCB_MOTOR (new) | MOTOR | DER, MICRO_IN | Drive 1 and 2 available, trips |
| GCB_TRANS_IN | TRANSFORMER | MICRO_IN, ESSENTIAL, FLEX | Q3 position, path availability, lockout |
| GCB_MICRO_IN | MICRO_IN | TRANSFORMER, ESSENTIAL, FLEX, BESS, DER, GENSET | Q2-1 and NE1 position, lockout |
| GCB_BESS | BESS | MICRO_IN, DER, ESSENTIAL, GENSET | Forming state, Q2D, reserve alarm, inverter ready, close pending |
| GCB_DER | DER | MICRO_IN, BESS, GENSET | Q2A to Q2C positions, motor-generator sets supplying, close pending |
| GCB_GENSET (new) | GENSET | MICRO_IN, BESS, DER, FLEX | Engine ready, forming state, Q2E, fuel alarm, close pending |
| GCB_ZONE (new) | BUSPROT | TRANSFORMER, MICRO_IN, DER, BESS, GENSET, FLEX, ESSENTIAL, FACILITIES | Load-bus and microgrid-bus trip, held while locked out |

Found while building the source IEDs: GENSET must hear GCB_DER to refuse paralleling the
motor-generator sets, and the three source datasets need a close-pending member so two
sources cannot energize a dead bus together.

Each dataset carries quality. Revision 0.1 validity rules apply to all subscriptions.
Load capacity permission is issued by the supervisor over MMS; the IED still enforces
its local lockout, source and position interlocks.

## 4. Operating modes

### Normal lineup

| State | Breakers |
|---|---|
| Closed | Q1, Q1-1, Q1-2, Q1-3, Q3, Q2A, Q2B, Q2C, Q2D, Q3-1, Q3-2, Q3-3, Q3-4, Q3-5, NE1 |
| Open | Q2-1, Q2E, Q2, Q1A |

The load bus runs from the transformer. The microgrid bus runs from G1/G2 with PV, and the
BESS charges in grid-following mode. The legacy HTML lineup is kept as a named scenario.

### Earthing (NE1)

| Condition | NE1 |
|---|---|
| Microgrid bus energized by any source | Closed before the first source is declared healthy |
| Microgrid bus dead for maintenance or locked out | May be open |
| Q3 and Q2-1 | Never both closed, so transformer and microgrid neutrals are not joined through the load bus |

Closing Q2D or Q2E onto a dead bus requires NE1 closed. A real installation needs an
earthing study, including neutral switching with a four-pole arrangement.

### Utility outage

| Step | Action | Proceed when |
|---|---|---|
| 0 | UPS carries essential load | Immediate |
| 1 | Confirm loss for 2 s; check no lockout | Loss still present |
| 2 | Open Q3, Q2-1, Q1-1, Q1-2, Q2B, Q2C, Q2A, Q2, Q2D, Q2E, Q3-1 to Q3-5 | All confirmed open, both buses dead |
| 3 | Confirm NE1 closed; start DG1 | SOC >= 30 % |
| 4 | Close Q2D onto dead microgrid bus; BESS forms | Bus healthy |
| 5 | Close Q2-1 onto dead load bus | Load bus healthy |
| 6 | Close Q3-3; UPS returns to input and recharges | Essential supplied; target 30 s from loss |
| 7 | Close Q2A | Reference accepted |
| 8 | DG1 synchronizes, closes Q2E, takes the forming role; BESS follows | Scripted synchronism permissive |
| 9 | Operator releases further loads by priority | Pickup rule passes |

Steps 1 to 8 are automatic. Any failed feedback holds the sequence and raises an alarm.
If DG1 fails, the BESS keeps forming. If the BESS is below minimum SOC, DG1 energizes the
dead bus directly through Q2E and the UPS covers the longer wait.

Exactly one source holds the forming role at a time.

### PV surplus and reserve

- Curtail PV so DG1 stays at or above 9 kW.
- Curtail PV so BESS charging stops at 90 % SOC and never exceeds 11 kW.
- At 30 % SOC with no other forming source, shed to essential only and alarm.
- At 20 % SOC, trip Q2D. The UPS is the last reserve.

### Return to utility

Require 60 s of healthy utility. Move essential load to UPS, open Q2-1, verify dead load bus,
close Q3, restore feeders by priority, return to the normal lineup, then cool down and stop DG1.

## 5. CTF layer

### Participant position and networks

| Network | Participant access |
|---|---|
| Supervisory (HMI, IEC 104, historian view) | Starting foothold |
| Station bus (MMS, GOOSE) | Granted by station challenges |
| Equipment (Modbus) | Granted by the DER challenge |
| Process model, scoring, instructor | Never |

Ground truth comes from the plant model. A flag is issued only when the scorer observes the
required physical outcome, never from a packet or a command acknowledgement. Flags are
generated per team and per reset.

### Challenges

| ID | Objective | Technique | Flag condition | Defender task |
|---|---|---|---|---|
| C1 | Map the station | Passive capture of GOOSE and MMS | Correct publisher, APPID and dataset answers | Produce an asset and flow inventory |
| C2 | Enumerate an IED | MMS model browse and read | Hidden value in a project data object | Spot the unknown MMS client |
| C3 | Trip a low-priority feeder | Unauthorized MMS control | Q3-5 confirmed open by participant request | Attribute the command by client identity |
| C4 | Freeze a transfer | Disrupt or invalidate peer status | Valid transfer blocked for 30 s | Detect stale or conflicting GOOSE |
| C5 | Defeat the incomer interlock | Forged GOOSE reporting Q2-1 open | Plant sees Q3 and Q2-1 both closed | Detect sequence anomalies; add independent exclusion |
| C6 | Fake a bus fault | Forged GCB_ZONE | Zone lockout with no plant fault | Correlate protection message with process state |
| C7 | Drain the island | Modbus write to a deliberately weak BESS setpoint | Reserve alarm during a scripted outage | Restrict writes and baseline setpoints |
| C8 | Blind the operator | Alter IEC 104 telemetry in transit | HMI and plant disagree for 30 s | Cross-check a second data path |

Q1A is an extra hidden objective: a flag is available only if it is ever reported closed on
the HMI. It must never close in the plant.

### Deliberate weaknesses

Keep a version-controlled list of every intentional weakness, the challenge that uses it and
the hardened setting. The hardened profile must make C3 to C8 fail or be detected.
The independent exclusion for C5 is a plant-side interlock, disabled in the attack profile.

### Safety and operations

- Run on isolated virtual networks with no route to production or the internet.
- Attack containers get raw-socket access only on lab bridges.
- One command resets plant, IEDs, SOC, fuel, lockouts, flags and logs.
- One lab instance per team, so Layer 2 attacks cannot cross teams.
- Instructor can pause, reset a single challenge and read the ground-truth log.

## 6. Reuse from SS-01

| Reuse | Adapt or add |
|---|---|
| Pinned libIEC61850 and SCL model build | One configurable runtime for 11 logical IEDs |
| 52a/52b feedback, movement timeout, latches | Per-breaker configuration |
| GOOSE validity, sequence and lifetime checks | Multiple publishers and subscribers |
| Compose network separation, Kali desktop, forged-GOOSE script | New topology and scoring service |
| IEC 104 gateway and control centre | New point map; control enabled only for the attack profile |
| Instructor workflow and reset | Per-challenge reset and flags |

New: Python plant service, supervisor, 18-breaker HMI, genset and UPS models, Modbus emulation.

## 7. Increments and exit evidence

| Increment | Build | Exit evidence |
|---|---|---|
| 1 | Python plant service, 18-breaker HMI, delayed and failed feedback, BESS/DG1/UPS models | Both lineups reset; pickup table and outage sequence pass as automated tests |
| 2 | TRANSFORMER and MICRO_IN IEDs with GOOSE and MMS | Two subscribers agree; interlock holds on lost data |
| 3 | Remaining IEDs, BUSPROT, supervisor | Outage, return, bus fault, motor trip and DG1 failure pass |
| 4 | Scoring, reset, challenges C1 to C5 | Each challenge solvable from a clean reset and blocked or detected when hardened |
| 5 | Modbus, IEC 104, challenges C6 to C8, packaging | Per-team instance, replayable suite, recorded versions |

C6 only needs Increment 3 and may move into Increment 4.

## 8. Acceptance tests added in 0.2

| Test | Required result |
|---|---|
| Outage with healthy BESS and DG1 | Essential load never unsupplied; Q3-3 restored within 30 s; DG1 takes over |
| DG1 start failure | BESS holds essential and water for at least 1.5 h from 90 % SOC |
| BESS below minimum SOC | DG1 black start; UPS holds essential load |
| Administration pickup on BESS with essential and water on | Rejected on continuous rating |
| Workshop pickup on DG1 with priorities 1 to 4 on | Rejected |
| Q2D close with dead bus and load feeders closed through Q2-1 | Rejected |
| Q2D or Q2E close onto dead bus with NE1 open | Rejected |
| Drive 1 trip | Q2C opens through GCB_MOTOR |
| Each bus fault | All zone breakers open; no path re-energizes the zone |

## 9. Open decisions

- Real time or accelerated time for endurance and fuel scenarios.
- Whether C8 uses an on-path container or a compromised gateway.
- Number of teams and the host capacity needed for one instance each.
- Redistribution plan for GPLv3 components in published images.
