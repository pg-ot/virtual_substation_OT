# Virtual microgrid lab: Increment 1

Fictional, illustrative training model of the 18-breaker microgrid in
[build-spec-v0.2](../docs/microgrid/build-spec-v0.2.md). It is separate from the SS-01
feeder lab and does not yet speak GOOSE, MMS, Modbus or IEC 104.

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

## Layout

| File | Owns |
|---|---|
| `ratings.py` | Lab values and the two lineups |
| `plant.py` | Breaker feedback, interlocks, energization, power balance, BESS, DG1, UPS, faults |
| `supervisor.py` | Outage recovery, return to utility, transfer, load shedding |
| `lab.py` | One simulation clock and the request interface |
| `server.py`, `web/index.html` | HTTP, server-sent events and the HMI |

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
- Interlocks are evaluated in the plant until the bay IEDs exist (Increment 2).
- Transformer and bus faults are scripted states.

## Measured in the model

With DG1 failed and PV unavailable, from a 90 % battery: essential plus water for about
1.6 h until the 30 % reserve sheds water, essential alone for about 0.4 h more until the
20 % cut-off, then about 18 minutes on the UPS.
