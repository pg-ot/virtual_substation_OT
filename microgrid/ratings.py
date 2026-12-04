"""Illustrative lab values from build-spec-v0.2.md section 2. Not equipment data."""

# Breaker tag -> description. NE1 is an earthing contactor, not one of the 18 breakers.
BREAKERS = {
    "Q1": "Utility incomer",
    "Q1-1": "M2 supply",
    "Q1-2": "M1 supply",
    "Q1-3": "Transformer primary",
    "Q1A": "G3 connection",
    "Q2": "Fleet EV charging",
    "Q2A": "PV system",
    "Q2B": "G2 connection",
    "Q2C": "G1 connection",
    "Q2D": "Battery storage feeder",
    "Q2E": "Diesel genset DG1",
    "Q2-1": "Microgrid incomer",
    "Q3": "Transformer incomer",
    "Q3-1": "Administration",
    "Q3-2": "Water services",
    "Q3-3": "Essential services",
    "Q3-4": "Facilities services and M3",
    "Q3-5": "Maintenance workshop",
}
EARTH = "NE1"
DEVICES = {**BREAKERS, EARTH: "Microgrid neutral earthing contactor"}

FEEDERS = ("Q3-1", "Q3-2", "Q3-3", "Q3-4", "Q3-5")
SOURCE_BREAKERS = ("Q2B", "Q2C", "Q2D", "Q2E")

# Load breaker -> (running kW, pickup factor)
LOADS = {
    "Q3-3": (10.0, 1.0),
    "Q3-2": (5.0, 1.5),
    "Q3-1": (7.5, 1.2),
    "Q3-4": (3.0, 1.5),
    "Q3-5": (6.0, 1.5),
    "Q2": (5.0, 1.0),
}
ESSENTIAL = "Q3-3"
# Lowest priority first: EV, workshop, facilities, administration, water.
SHED_ORDER = ("Q2", "Q3-5", "Q3-4", "Q3-1", "Q3-2")
RESTORE_ORDER = ("Q3-3", "Q3-2", "Q3-1", "Q3-4", "Q3-5")

TRANSFORMER_KW = 40.0
MG_SET_KW = 14.0
PV_KW = 5.0

BESS_KW = 22.0
BESS_SHORT_KW = 26.4
BESS_KWH = 44.0
BESS_CHARGE_KW = 11.0
SOC_CEILING = 90.0
SOC_BLACK_START = 30.0
SOC_CUTOFF = 20.0
BESS_EFFICIENCY = 0.92  # discharge; charging is modelled lossless

DG_KW = 30.0
DG_SHORT_KW = 33.0
DG_STEP_KW = 15.0
DG_MIN_KW = 9.0
DG_FUEL_L = 100.0
DG_L_PER_KWH = 0.3
DG_FUEL_LOW_L = 20.0      # fuel alarm
DG_START_S = 15.0
DG_COOLDOWN_S = 30.0

UPS_KWH = 3.0
UPS_RECHARGE_KW = 2.0
UPS_LOW_KWH = 0.6        # charge alarm, 20 %

OPERATE_S = 0.2          # nominal breaker travel
FEEDBACK_TIMEOUT_S = 2.0  # command fails if feedback has not arrived
IED_RESPONSE_S = 8.0     # supervisor deadline for an IED command to terminate
IED_READY_S = 3.0        # supervisor wait for an IED to report its close permissive
FAULT_CLEAR_S = 1.5      # a bus fault still energized after this is an alarm
SYNC_S = 2.0             # scripted synchronism check
OVERLOAD_TRIP_S = 10.0   # above continuous rating
SHORT_TRIP_S = 1.0       # above short-term rating
OUTAGE_CONFIRM_S = 2.0
UTILITY_RETURN_S = 60.0

LINEUPS = {
    # Closed devices; everything else is open.
    "normal": ("Q1", "Q1-1", "Q1-2", "Q1-3", "Q3", "Q2A", "Q2B", "Q2C", "Q2D",
               "Q3-1", "Q3-2", "Q3-3", "Q3-4", "Q3-5", EARTH),
    # The original HTML simulator's starting state, plus Q2E open and NE1 closed.
    "legacy": ("Q1", "Q1-1", "Q1-2", "Q2A", "Q2B", "Q2C", "Q2-1", "Q3-1", "Q3-3", EARTH),
}
