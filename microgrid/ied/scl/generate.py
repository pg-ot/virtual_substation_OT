"""Builds microgrid.scd and the IED model files from the table below.

    python microgrid/ied/scl/generate.py          (needs Java for genconfig.jar)

Add an IED here, in ../src/bays.hpp and in ../../fieldio.py. The data model is
minimal and has not been validated against the official SCL schema.
"""
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
GENCONFIG = HERE.parents[2] / "libiec61850" / "tools" / "model_generator" / "genconfig.jar"

# name: (switch logical nodes, subscribed publishers, (APPID, MAC last octet, GOOSE members) or None)
# GOOSE members, in dataset order: a switch position or a GGIO1 signal number.
IEDS = {
    "UTILITY": (["XCBR"], [], ("1013", "13", ["sw1", 1, 2, 4])),
    "MOTOR": (["XCBR", "XCBR"], ["UTILITY"], ("1014", "14", ["sw1", "sw2", 5, 6])),
    "TRANSFORMER": (["XCBR", "XCBR"], ["MICRO_IN", "UTILITY", "BUSPROT"], ("1011", "11", ["sw1", 1, 2, 4])),
    "MICRO_IN": (["XCBR", "XSWI"], ["TRANSFORMER", "MOTOR", "BESS", "DER", "GENSET", "BUSPROT"],
                 ("1012", "12", ["sw1", 1, 2, 4, "sw2"])),
    "BESS": (["XCBR"], ["UTILITY", "MICRO_IN", "DER", "GENSET", "BUSPROT"], ("1015", "15", ["sw1", 5, 6, 7, 4])),
    "DER": (["XCBR", "XCBR", "XCBR"], ["MOTOR", "MICRO_IN", "BESS", "GENSET", "BUSPROT"],
            ("1016", "16", ["sw1", "sw2", "sw3", 5, 4])),
    "GENSET": (["XCBR"], ["UTILITY", "MICRO_IN", "BESS", "DER", "BUSPROT"], ("1017", "17", ["sw1", 5, 6, 7, 4])),
    "BUSPROT": ([], [], ("1018", "18", [5, 6])),
    "FLEX": (["XCBR", "XCBR", "XCBR"], ["TRANSFORMER", "MICRO_IN", "GENSET", "BUSPROT"], None),
    "ESSENTIAL": (["XCBR", "XCBR"], ["TRANSFORMER", "MICRO_IN", "BESS", "BUSPROT"], None),
    "FACILITIES": (["XCBR", "XCBR"], ["BUSPROT"], None),
}


# Further GGIO1 signals carried in the Status report.
STATUS_SIGNALS = {"ESSENTIAL": [5, 6], "BUSPROT": [5, 6]}


def switch_instances(classes):
    """[('XCBR', 1), ('XCBR', 2)] or [('XCBR', 1), ('XSWI', 1)]."""
    seen, result = {}, []
    for cls in classes:
        seen[cls] = seen.get(cls, 0) + 1
        result.append((cls, seen[cls]))
    return result


def fcda(cls, inst, do, da=None):
    extra = f' daName="{da}"' if da else ""
    return f'              <FCDA ldInst="LD0" lnClass="{cls}" lnInst="{inst}" doName="{do}"{extra} fc="ST"/>'


def connected_ap(name, appid, mac):
    return f'''      <ConnectedAP iedName="{name}" apName="AP1">
        <GSE ldInst="LD0" cbName="gcbPeer">
          <Address>
            <P type="MAC-Address">01-0C-CD-01-00-{mac}</P>
            <P type="APPID">{appid}</P>
            <P type="VLAN-ID">000</P>
            <P type="VLAN-PRIORITY">4</P>
          </Address>
          <MinTime unit="s" multiplier="m">20</MinTime>
          <MaxTime unit="s" multiplier="m">500</MaxTime>
        </GSE>
      </ConnectedAP>'''


def ied(name, classes, subscriptions, goose):
    switches = switch_instances(classes)
    status = [fcda(cls, inst, "Pos") for cls, inst in switches]
    status += [fcda("CILO", n, "EnaCls") for n in range(1, len(switches) + 1)]
    status += [fcda("GGIO", 1, f"Ind{i}") for i in (1, 2, 3, 4, *STATUS_SIGNALS.get(name, []))]
    status += [fcda("LGOS", n, "St") for n in range(1, len(subscriptions) + 1)]
    datasets = [("Status", status)]
    control = ""
    if goose:
        peer = []
        for member in goose[2]:
            if isinstance(member, str):
                cls, inst = switches[int(member[2:]) - 1]
                peer += [fcda(cls, inst, "Pos", "stVal"), fcda(cls, inst, "Pos", "q")]
            else:
                peer += [fcda("GGIO", 1, f"Ind{member}", "stVal"), fcda("GGIO", 1, f"Ind{member}", "q")]
        datasets.append(("Peer", peer))
        control = f'\n            <GSEControl name="gcbPeer" appID="{name}Peer" datSet="Peer" confRev="1" type="GOOSE"/>'
    sets = "\n".join(f'            <DataSet name="{n}">\n' + "\n".join(m) + "\n            </DataSet>" for n, m in datasets)
    nodes = [f'<LN lnClass="{cls}" inst="{inst}" lnType="SwitchPosition_{cls}"/>' for cls, inst in switches]
    for n in range(1, len(switches) + 1):
        nodes.append(f'''<LN lnClass="CSWI" inst="{n}" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>''')
    nodes += [f'<LN lnClass="CILO" inst="{n}" lnType="Interlock"/>' for n in range(1, len(switches) + 1)]
    nodes.append('<LN lnClass="GGIO" inst="1" lnType="BaySignals"/>')
    nodes += [f'<LN lnClass="LGOS" inst="{n}" lnType="Subscription"/>' for n in range(1, len(subscriptions) + 1)]
    body = "\n".join("          " + node for node in nodes)
    return f'''  <IED name="{name}">
    <AccessPoint name="AP1">
      <Server>
        <Authentication/>
        <LDevice inst="LD0">
          <LN0 lnClass="LLN0" inst="" lnType="BayLN0">
{sets}
            <ReportControl name="brcbStatus" rptID="{name}Status" datSet="Status" confRev="1"
                           buffered="true" bufTime="0" intgPd="0">
              <TrgOps dchg="true" qchg="true" gi="true"/>
              <OptFields seqNum="true" timeStamp="true" reasonCode="true" dataSet="true" configRef="true" entryID="true"/>
              <RptEnabled max="3"/>
            </ReportControl>{control}
          </LN0>
          <LN lnClass="LPHD" inst="1" lnType="BayLPHD"/>
{body}
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>'''


def lnode(i, cls, dos):
    return f'    <LNodeType id="{i}" lnClass="{cls}">' + "".join(f'<DO name="{n}" type="{t}"/>' for n, t in dos) + "</LNodeType>"


def dotype(i, cdc, inner):
    return f'    <DOType id="{i}" cdc="{cdc}">{inner}</DOType>'


def enum(i, values):
    return f'    <EnumType id="{i}">' + "".join(f'<EnumVal ord="{o}">{v}</EnumVal>' for o, v in values) + "</EnumType>"


def templates():
    quality = '<DA name="q" bType="Quality" fc="ST" qchg="true"/><DA name="t" bType="Timestamp" fc="ST"/>'
    origin = ('<BDA name="origin" bType="Struct" type="Origin"/><BDA name="ctlNum" bType="INT8U"/>'
              '<BDA name="T" bType="Timestamp"/><BDA name="Test" bType="BOOLEAN"/>')
    return [
        lnode("BayLN0", "LLN0", [("Beh", "Behaviour")]),
        lnode("BayLPHD", "LPHD", [("PhyHealth", "Health")]),
        lnode("SwitchPosition_XCBR", "XCBR", [("Pos", "PositionStatus")]),
        lnode("SwitchPosition_XSWI", "XSWI", [("Pos", "PositionStatus")]),
        lnode("SwitchControl", "CSWI", [("Pos", "PositionControl")]),
        lnode("Interlock", "CILO", [("EnaCls", "Single"), ("EnaOpn", "Single")]),
        lnode("BaySignals", "GGIO", [(f"Ind{i}", "Single") for i in range(1, 8)]),
        lnode("Subscription", "LGOS", [("St", "Single")]),
        dotype("Behaviour", "ENS", '<DA name="stVal" bType="Enum" type="BehaviourKind" fc="ST" dchg="true"><Val>on</Val></DA>' + quality),
        dotype("Health", "ENS", '<DA name="stVal" bType="Enum" type="HealthKind" fc="ST" dchg="true"><Val>Ok</Val></DA>' + quality),
        dotype("Single", "SPS", '<DA name="stVal" bType="BOOLEAN" fc="ST" dchg="true"/>' + quality),
        dotype("PositionStatus", "DPC", '<DA name="stVal" bType="Dbpos" fc="ST" dchg="true"/>' + quality
               + '<DA name="ctlModel" bType="Enum" type="ControlModel" fc="CF"><Val>status-only</Val></DA>'),
        dotype("PositionControl", "DPC", '<DA name="stVal" bType="Dbpos" fc="ST" dchg="true"/>' + quality
               + '<DA name="stSeld" bType="BOOLEAN" fc="ST" dchg="true"/>'
               + '<DA name="ctlModel" bType="Enum" type="ControlModel" fc="CF"/>'
               + '<DA name="SBOw" bType="Struct" type="Operate" fc="CO"/>'
               + '<DA name="Oper" bType="Struct" type="Operate" fc="CO"/>'
               + '<DA name="Cancel" bType="Struct" type="Cancel" fc="CO"/>'),
        '    <DAType id="Origin"><BDA name="orCat" bType="Enum" type="OriginCategory"/><BDA name="orIdent" bType="Octet64"/></DAType>',
        f'    <DAType id="Operate"><BDA name="ctlVal" bType="BOOLEAN"/>{origin}<BDA name="Check" bType="Check"/></DAType>',
        f'    <DAType id="Cancel"><BDA name="ctlVal" bType="BOOLEAN"/>{origin}</DAType>',
        enum("ControlModel", enumerate(["status-only", "direct-with-normal-security", "sbo-with-normal-security",
                                        "direct-with-enhanced-security", "sbo-with-enhanced-security"])),
        enum("BehaviourKind", [(1, "on"), (2, "blocked"), (3, "test"), (4, "test/blocked"), (5, "off")]),
        enum("HealthKind", [(1, "Ok"), (2, "Warning"), (3, "Alarm")]),
        enum("OriginCategory", enumerate(["not-supported", "bay-control", "station-control", "remote-control",
                                          "automatic-bay", "automatic-station", "automatic-remote", "maintenance", "process"])),
    ]


def main():
    comm = "\n".join(connected_ap(name, goose[0], goose[1]) for name, (_, _, goose) in IEDS.items() if goose)
    bodies = "\n".join(ied(name, *definition) for name, definition in IEDS.items())
    types = "\n".join(templates())
    scd = f'''<?xml version="1.0" encoding="UTF-8"?>
<SCL xmlns="http://www.iec.ch/61850/2003/SCL" version="2007" revision="B">
  <Header id="MICROGRID-LAB" version="2" revision="0"/>
  <Communication>
    <SubNetwork name="StationBus" type="8-MMS">
{comm}
    </SubNetwork>
  </Communication>
{bodies}
  <DataTypeTemplates>
{types}
  </DataTypeTemplates>
</SCL>
'''
    (HERE / "microgrid.scd").write_text(scd, encoding="utf-8", newline="\n")
    for name in IEDS:
        target = HERE.parent / "models" / f"{name}.cfg"
        subprocess.run(["java", "-jar", str(GENCONFIG), str(HERE / "microgrid.scd"), "-ied", name, str(target)],
                       check=True, stdout=subprocess.DEVNULL)
        print(target.name)


if __name__ == "__main__":
    main()
