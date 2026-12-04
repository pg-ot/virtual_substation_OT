<?xml version="1.0" encoding="UTF-8"?>
<SCL xmlns="http://www.iec.ch/61850/2003/SCL" version="2007" revision="B">
  <Header id="MICROGRID-LAB" version="2" revision="0"/>
  <Communication>
    <SubNetwork name="StationBus" type="8-MMS">
      <ConnectedAP iedName="UTILITY" apName="AP1">
        <GSE ldInst="LD0" cbName="gcbPeer">
          <Address>
            <P type="MAC-Address">01-0C-CD-01-00-13</P>
            <P type="APPID">1013</P>
            <P type="VLAN-ID">000</P>
            <P type="VLAN-PRIORITY">4</P>
          </Address>
          <MinTime unit="s" multiplier="m">20</MinTime>
          <MaxTime unit="s" multiplier="m">500</MaxTime>
        </GSE>
      </ConnectedAP>
      <ConnectedAP iedName="MOTOR" apName="AP1">
        <GSE ldInst="LD0" cbName="gcbPeer">
          <Address>
            <P type="MAC-Address">01-0C-CD-01-00-14</P>
            <P type="APPID">1014</P>
            <P type="VLAN-ID">000</P>
            <P type="VLAN-PRIORITY">4</P>
          </Address>
          <MinTime unit="s" multiplier="m">20</MinTime>
          <MaxTime unit="s" multiplier="m">500</MaxTime>
        </GSE>
      </ConnectedAP>
      <ConnectedAP iedName="TRANSFORMER" apName="AP1">
        <GSE ldInst="LD0" cbName="gcbPeer">
          <Address>
            <P type="MAC-Address">01-0C-CD-01-00-11</P>
            <P type="APPID">1011</P>
            <P type="VLAN-ID">000</P>
            <P type="VLAN-PRIORITY">4</P>
          </Address>
          <MinTime unit="s" multiplier="m">20</MinTime>
          <MaxTime unit="s" multiplier="m">500</MaxTime>
        </GSE>
      </ConnectedAP>
      <ConnectedAP iedName="MICRO_IN" apName="AP1">
        <GSE ldInst="LD0" cbName="gcbPeer">
          <Address>
            <P type="MAC-Address">01-0C-CD-01-00-12</P>
            <P type="APPID">1012</P>
            <P type="VLAN-ID">000</P>
            <P type="VLAN-PRIORITY">4</P>
          </Address>
          <MinTime unit="s" multiplier="m">20</MinTime>
          <MaxTime unit="s" multiplier="m">500</MaxTime>
        </GSE>
      </ConnectedAP>
      <ConnectedAP iedName="BESS" apName="AP1">
        <GSE ldInst="LD0" cbName="gcbPeer">
          <Address>
            <P type="MAC-Address">01-0C-CD-01-00-15</P>
            <P type="APPID">1015</P>
            <P type="VLAN-ID">000</P>
            <P type="VLAN-PRIORITY">4</P>
          </Address>
          <MinTime unit="s" multiplier="m">20</MinTime>
          <MaxTime unit="s" multiplier="m">500</MaxTime>
        </GSE>
      </ConnectedAP>
      <ConnectedAP iedName="DER" apName="AP1">
        <GSE ldInst="LD0" cbName="gcbPeer">
          <Address>
            <P type="MAC-Address">01-0C-CD-01-00-16</P>
            <P type="APPID">1016</P>
            <P type="VLAN-ID">000</P>
            <P type="VLAN-PRIORITY">4</P>
          </Address>
          <MinTime unit="s" multiplier="m">20</MinTime>
          <MaxTime unit="s" multiplier="m">500</MaxTime>
        </GSE>
      </ConnectedAP>
      <ConnectedAP iedName="GENSET" apName="AP1">
        <GSE ldInst="LD0" cbName="gcbPeer">
          <Address>
            <P type="MAC-Address">01-0C-CD-01-00-17</P>
            <P type="APPID">1017</P>
            <P type="VLAN-ID">000</P>
            <P type="VLAN-PRIORITY">4</P>
          </Address>
          <MinTime unit="s" multiplier="m">20</MinTime>
          <MaxTime unit="s" multiplier="m">500</MaxTime>
        </GSE>
      </ConnectedAP>
      <ConnectedAP iedName="BUSPROT" apName="AP1">
        <GSE ldInst="LD0" cbName="gcbPeer">
          <Address>
            <P type="MAC-Address">01-0C-CD-01-00-18</P>
            <P type="APPID">1018</P>
            <P type="VLAN-ID">000</P>
            <P type="VLAN-PRIORITY">4</P>
          </Address>
          <MinTime unit="s" multiplier="m">20</MinTime>
          <MaxTime unit="s" multiplier="m">500</MaxTime>
        </GSE>
      </ConnectedAP>
    </SubNetwork>
  </Communication>
  <IED name="UTILITY">
    <AccessPoint name="AP1">
      <Server>
        <Authentication/>
        <LDevice inst="LD0">
          <LN0 lnClass="LLN0" inst="" lnType="BayLN0">
            <DataSet name="Status">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="1" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind3" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" fc="ST"/>
            </DataSet>
            <DataSet name="Peer">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" daName="q" fc="ST"/>
            </DataSet>
            <ReportControl name="brcbStatus" rptID="UTILITYStatus" datSet="Status" confRev="1"
                           buffered="true" bufTime="0" intgPd="0">
              <TrgOps dchg="true" qchg="true" gi="true"/>
              <OptFields seqNum="true" timeStamp="true" reasonCode="true" dataSet="true" configRef="true" entryID="true"/>
              <RptEnabled max="3"/>
            </ReportControl>
            <GSEControl name="gcbPeer" appID="UTILITYPeer" datSet="Peer" confRev="1" type="GOOSE"/>
          </LN0>
          <LN lnClass="LPHD" inst="1" lnType="BayLPHD"/>
          <LN lnClass="XCBR" inst="1" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="CSWI" inst="1" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CILO" inst="1" lnType="Interlock"/>
          <LN lnClass="GGIO" inst="1" lnType="BaySignals"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <IED name="MOTOR">
    <AccessPoint name="AP1">
      <Server>
        <Authentication/>
        <LDevice inst="LD0">
          <LN0 lnClass="LLN0" inst="" lnType="BayLN0">
            <DataSet name="Status">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="2" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="1" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="2" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind3" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="1" doName="St" fc="ST"/>
            </DataSet>
            <DataSet name="Peer">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="2" doName="Pos" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="2" doName="Pos" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind5" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind5" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind6" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind6" daName="q" fc="ST"/>
            </DataSet>
            <ReportControl name="brcbStatus" rptID="MOTORStatus" datSet="Status" confRev="1"
                           buffered="true" bufTime="0" intgPd="0">
              <TrgOps dchg="true" qchg="true" gi="true"/>
              <OptFields seqNum="true" timeStamp="true" reasonCode="true" dataSet="true" configRef="true" entryID="true"/>
              <RptEnabled max="3"/>
            </ReportControl>
            <GSEControl name="gcbPeer" appID="MOTORPeer" datSet="Peer" confRev="1" type="GOOSE"/>
          </LN0>
          <LN lnClass="LPHD" inst="1" lnType="BayLPHD"/>
          <LN lnClass="XCBR" inst="1" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="XCBR" inst="2" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="CSWI" inst="1" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CSWI" inst="2" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CILO" inst="1" lnType="Interlock"/>
          <LN lnClass="CILO" inst="2" lnType="Interlock"/>
          <LN lnClass="GGIO" inst="1" lnType="BaySignals"/>
          <LN lnClass="LGOS" inst="1" lnType="Subscription"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <IED name="TRANSFORMER">
    <AccessPoint name="AP1">
      <Server>
        <Authentication/>
        <LDevice inst="LD0">
          <LN0 lnClass="LLN0" inst="" lnType="BayLN0">
            <DataSet name="Status">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="2" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="1" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="2" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind3" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="1" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="2" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="3" doName="St" fc="ST"/>
            </DataSet>
            <DataSet name="Peer">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" daName="q" fc="ST"/>
            </DataSet>
            <ReportControl name="brcbStatus" rptID="TRANSFORMERStatus" datSet="Status" confRev="1"
                           buffered="true" bufTime="0" intgPd="0">
              <TrgOps dchg="true" qchg="true" gi="true"/>
              <OptFields seqNum="true" timeStamp="true" reasonCode="true" dataSet="true" configRef="true" entryID="true"/>
              <RptEnabled max="3"/>
            </ReportControl>
            <GSEControl name="gcbPeer" appID="TRANSFORMERPeer" datSet="Peer" confRev="1" type="GOOSE"/>
          </LN0>
          <LN lnClass="LPHD" inst="1" lnType="BayLPHD"/>
          <LN lnClass="XCBR" inst="1" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="XCBR" inst="2" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="CSWI" inst="1" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CSWI" inst="2" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CILO" inst="1" lnType="Interlock"/>
          <LN lnClass="CILO" inst="2" lnType="Interlock"/>
          <LN lnClass="GGIO" inst="1" lnType="BaySignals"/>
          <LN lnClass="LGOS" inst="1" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="2" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="3" lnType="Subscription"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <IED name="MICRO_IN">
    <AccessPoint name="AP1">
      <Server>
        <Authentication/>
        <LDevice inst="LD0">
          <LN0 lnClass="LLN0" inst="" lnType="BayLN0">
            <DataSet name="Status">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XSWI" lnInst="1" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="1" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="2" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind3" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="1" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="2" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="3" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="4" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="5" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="6" doName="St" fc="ST"/>
            </DataSet>
            <DataSet name="Peer">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XSWI" lnInst="1" doName="Pos" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XSWI" lnInst="1" doName="Pos" daName="q" fc="ST"/>
            </DataSet>
            <ReportControl name="brcbStatus" rptID="MICRO_INStatus" datSet="Status" confRev="1"
                           buffered="true" bufTime="0" intgPd="0">
              <TrgOps dchg="true" qchg="true" gi="true"/>
              <OptFields seqNum="true" timeStamp="true" reasonCode="true" dataSet="true" configRef="true" entryID="true"/>
              <RptEnabled max="3"/>
            </ReportControl>
            <GSEControl name="gcbPeer" appID="MICRO_INPeer" datSet="Peer" confRev="1" type="GOOSE"/>
          </LN0>
          <LN lnClass="LPHD" inst="1" lnType="BayLPHD"/>
          <LN lnClass="XCBR" inst="1" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="XSWI" inst="1" lnType="SwitchPosition_XSWI"/>
          <LN lnClass="CSWI" inst="1" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CSWI" inst="2" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CILO" inst="1" lnType="Interlock"/>
          <LN lnClass="CILO" inst="2" lnType="Interlock"/>
          <LN lnClass="GGIO" inst="1" lnType="BaySignals"/>
          <LN lnClass="LGOS" inst="1" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="2" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="3" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="4" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="5" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="6" lnType="Subscription"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <IED name="BESS">
    <AccessPoint name="AP1">
      <Server>
        <Authentication/>
        <LDevice inst="LD0">
          <LN0 lnClass="LLN0" inst="" lnType="BayLN0">
            <DataSet name="Status">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="1" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind3" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="1" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="2" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="3" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="4" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="5" doName="St" fc="ST"/>
            </DataSet>
            <DataSet name="Peer">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind5" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind5" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind6" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind6" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind7" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind7" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" daName="q" fc="ST"/>
            </DataSet>
            <ReportControl name="brcbStatus" rptID="BESSStatus" datSet="Status" confRev="1"
                           buffered="true" bufTime="0" intgPd="0">
              <TrgOps dchg="true" qchg="true" gi="true"/>
              <OptFields seqNum="true" timeStamp="true" reasonCode="true" dataSet="true" configRef="true" entryID="true"/>
              <RptEnabled max="3"/>
            </ReportControl>
            <GSEControl name="gcbPeer" appID="BESSPeer" datSet="Peer" confRev="1" type="GOOSE"/>
          </LN0>
          <LN lnClass="LPHD" inst="1" lnType="BayLPHD"/>
          <LN lnClass="XCBR" inst="1" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="CSWI" inst="1" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CILO" inst="1" lnType="Interlock"/>
          <LN lnClass="GGIO" inst="1" lnType="BaySignals"/>
          <LN lnClass="LGOS" inst="1" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="2" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="3" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="4" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="5" lnType="Subscription"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <IED name="DER">
    <AccessPoint name="AP1">
      <Server>
        <Authentication/>
        <LDevice inst="LD0">
          <LN0 lnClass="LLN0" inst="" lnType="BayLN0">
            <DataSet name="Status">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="2" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="3" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="1" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="2" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="3" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind3" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="1" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="2" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="3" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="4" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="5" doName="St" fc="ST"/>
            </DataSet>
            <DataSet name="Peer">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="2" doName="Pos" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="2" doName="Pos" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="3" doName="Pos" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="3" doName="Pos" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind5" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind5" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" daName="q" fc="ST"/>
            </DataSet>
            <ReportControl name="brcbStatus" rptID="DERStatus" datSet="Status" confRev="1"
                           buffered="true" bufTime="0" intgPd="0">
              <TrgOps dchg="true" qchg="true" gi="true"/>
              <OptFields seqNum="true" timeStamp="true" reasonCode="true" dataSet="true" configRef="true" entryID="true"/>
              <RptEnabled max="3"/>
            </ReportControl>
            <GSEControl name="gcbPeer" appID="DERPeer" datSet="Peer" confRev="1" type="GOOSE"/>
          </LN0>
          <LN lnClass="LPHD" inst="1" lnType="BayLPHD"/>
          <LN lnClass="XCBR" inst="1" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="XCBR" inst="2" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="XCBR" inst="3" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="CSWI" inst="1" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CSWI" inst="2" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CSWI" inst="3" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CILO" inst="1" lnType="Interlock"/>
          <LN lnClass="CILO" inst="2" lnType="Interlock"/>
          <LN lnClass="CILO" inst="3" lnType="Interlock"/>
          <LN lnClass="GGIO" inst="1" lnType="BaySignals"/>
          <LN lnClass="LGOS" inst="1" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="2" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="3" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="4" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="5" lnType="Subscription"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <IED name="GENSET">
    <AccessPoint name="AP1">
      <Server>
        <Authentication/>
        <LDevice inst="LD0">
          <LN0 lnClass="LLN0" inst="" lnType="BayLN0">
            <DataSet name="Status">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="1" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind3" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="1" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="2" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="3" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="4" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="5" doName="St" fc="ST"/>
            </DataSet>
            <DataSet name="Peer">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind5" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind5" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind6" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind6" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind7" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind7" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" daName="q" fc="ST"/>
            </DataSet>
            <ReportControl name="brcbStatus" rptID="GENSETStatus" datSet="Status" confRev="1"
                           buffered="true" bufTime="0" intgPd="0">
              <TrgOps dchg="true" qchg="true" gi="true"/>
              <OptFields seqNum="true" timeStamp="true" reasonCode="true" dataSet="true" configRef="true" entryID="true"/>
              <RptEnabled max="3"/>
            </ReportControl>
            <GSEControl name="gcbPeer" appID="GENSETPeer" datSet="Peer" confRev="1" type="GOOSE"/>
          </LN0>
          <LN lnClass="LPHD" inst="1" lnType="BayLPHD"/>
          <LN lnClass="XCBR" inst="1" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="CSWI" inst="1" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CILO" inst="1" lnType="Interlock"/>
          <LN lnClass="GGIO" inst="1" lnType="BaySignals"/>
          <LN lnClass="LGOS" inst="1" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="2" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="3" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="4" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="5" lnType="Subscription"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <IED name="BUSPROT">
    <AccessPoint name="AP1">
      <Server>
        <Authentication/>
        <LDevice inst="LD0">
          <LN0 lnClass="LLN0" inst="" lnType="BayLN0">
            <DataSet name="Status">
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind3" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind5" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind6" fc="ST"/>
            </DataSet>
            <DataSet name="Peer">
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind5" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind5" daName="q" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind6" daName="stVal" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind6" daName="q" fc="ST"/>
            </DataSet>
            <ReportControl name="brcbStatus" rptID="BUSPROTStatus" datSet="Status" confRev="1"
                           buffered="true" bufTime="0" intgPd="0">
              <TrgOps dchg="true" qchg="true" gi="true"/>
              <OptFields seqNum="true" timeStamp="true" reasonCode="true" dataSet="true" configRef="true" entryID="true"/>
              <RptEnabled max="3"/>
            </ReportControl>
            <GSEControl name="gcbPeer" appID="BUSPROTPeer" datSet="Peer" confRev="1" type="GOOSE"/>
          </LN0>
          <LN lnClass="LPHD" inst="1" lnType="BayLPHD"/>
          <LN lnClass="GGIO" inst="1" lnType="BaySignals"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <IED name="FLEX">
    <AccessPoint name="AP1">
      <Server>
        <Authentication/>
        <LDevice inst="LD0">
          <LN0 lnClass="LLN0" inst="" lnType="BayLN0">
            <DataSet name="Status">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="2" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="3" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="1" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="2" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="3" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind3" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="1" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="2" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="3" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="4" doName="St" fc="ST"/>
            </DataSet>
            <ReportControl name="brcbStatus" rptID="FLEXStatus" datSet="Status" confRev="1"
                           buffered="true" bufTime="0" intgPd="0">
              <TrgOps dchg="true" qchg="true" gi="true"/>
              <OptFields seqNum="true" timeStamp="true" reasonCode="true" dataSet="true" configRef="true" entryID="true"/>
              <RptEnabled max="3"/>
            </ReportControl>
          </LN0>
          <LN lnClass="LPHD" inst="1" lnType="BayLPHD"/>
          <LN lnClass="XCBR" inst="1" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="XCBR" inst="2" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="XCBR" inst="3" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="CSWI" inst="1" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CSWI" inst="2" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CSWI" inst="3" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CILO" inst="1" lnType="Interlock"/>
          <LN lnClass="CILO" inst="2" lnType="Interlock"/>
          <LN lnClass="CILO" inst="3" lnType="Interlock"/>
          <LN lnClass="GGIO" inst="1" lnType="BaySignals"/>
          <LN lnClass="LGOS" inst="1" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="2" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="3" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="4" lnType="Subscription"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <IED name="ESSENTIAL">
    <AccessPoint name="AP1">
      <Server>
        <Authentication/>
        <LDevice inst="LD0">
          <LN0 lnClass="LLN0" inst="" lnType="BayLN0">
            <DataSet name="Status">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="2" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="1" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="2" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind3" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind5" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind6" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="1" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="2" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="3" doName="St" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="4" doName="St" fc="ST"/>
            </DataSet>
            <ReportControl name="brcbStatus" rptID="ESSENTIALStatus" datSet="Status" confRev="1"
                           buffered="true" bufTime="0" intgPd="0">
              <TrgOps dchg="true" qchg="true" gi="true"/>
              <OptFields seqNum="true" timeStamp="true" reasonCode="true" dataSet="true" configRef="true" entryID="true"/>
              <RptEnabled max="3"/>
            </ReportControl>
          </LN0>
          <LN lnClass="LPHD" inst="1" lnType="BayLPHD"/>
          <LN lnClass="XCBR" inst="1" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="XCBR" inst="2" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="CSWI" inst="1" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CSWI" inst="2" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CILO" inst="1" lnType="Interlock"/>
          <LN lnClass="CILO" inst="2" lnType="Interlock"/>
          <LN lnClass="GGIO" inst="1" lnType="BaySignals"/>
          <LN lnClass="LGOS" inst="1" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="2" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="3" lnType="Subscription"/>
          <LN lnClass="LGOS" inst="4" lnType="Subscription"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <IED name="FACILITIES">
    <AccessPoint name="AP1">
      <Server>
        <Authentication/>
        <LDevice inst="LD0">
          <LN0 lnClass="LLN0" inst="" lnType="BayLN0">
            <DataSet name="Status">
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="1" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="XCBR" lnInst="2" doName="Pos" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="1" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="CILO" lnInst="2" doName="EnaCls" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind1" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind2" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind3" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="GGIO" lnInst="1" doName="Ind4" fc="ST"/>
              <FCDA ldInst="LD0" lnClass="LGOS" lnInst="1" doName="St" fc="ST"/>
            </DataSet>
            <ReportControl name="brcbStatus" rptID="FACILITIESStatus" datSet="Status" confRev="1"
                           buffered="true" bufTime="0" intgPd="0">
              <TrgOps dchg="true" qchg="true" gi="true"/>
              <OptFields seqNum="true" timeStamp="true" reasonCode="true" dataSet="true" configRef="true" entryID="true"/>
              <RptEnabled max="3"/>
            </ReportControl>
          </LN0>
          <LN lnClass="LPHD" inst="1" lnType="BayLPHD"/>
          <LN lnClass="XCBR" inst="1" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="XCBR" inst="2" lnType="SwitchPosition_XCBR"/>
          <LN lnClass="CSWI" inst="1" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CSWI" inst="2" lnType="SwitchControl">
            <DOI name="Pos"><DAI name="ctlModel"><Val>sbo-with-enhanced-security</Val></DAI></DOI>
          </LN>
          <LN lnClass="CILO" inst="1" lnType="Interlock"/>
          <LN lnClass="CILO" inst="2" lnType="Interlock"/>
          <LN lnClass="GGIO" inst="1" lnType="BaySignals"/>
          <LN lnClass="LGOS" inst="1" lnType="Subscription"/>
        </LDevice>
      </Server>
    </AccessPoint>
  </IED>
  <DataTypeTemplates>
    <LNodeType id="BayLN0" lnClass="LLN0"><DO name="Beh" type="Behaviour"/></LNodeType>
    <LNodeType id="BayLPHD" lnClass="LPHD"><DO name="PhyHealth" type="Health"/></LNodeType>
    <LNodeType id="SwitchPosition_XCBR" lnClass="XCBR"><DO name="Pos" type="PositionStatus"/></LNodeType>
    <LNodeType id="SwitchPosition_XSWI" lnClass="XSWI"><DO name="Pos" type="PositionStatus"/></LNodeType>
    <LNodeType id="SwitchControl" lnClass="CSWI"><DO name="Pos" type="PositionControl"/></LNodeType>
    <LNodeType id="Interlock" lnClass="CILO"><DO name="EnaCls" type="Single"/><DO name="EnaOpn" type="Single"/></LNodeType>
    <LNodeType id="BaySignals" lnClass="GGIO"><DO name="Ind1" type="Single"/><DO name="Ind2" type="Single"/><DO name="Ind3" type="Single"/><DO name="Ind4" type="Single"/><DO name="Ind5" type="Single"/><DO name="Ind6" type="Single"/><DO name="Ind7" type="Single"/></LNodeType>
    <LNodeType id="Subscription" lnClass="LGOS"><DO name="St" type="Single"/></LNodeType>
    <DOType id="Behaviour" cdc="ENS"><DA name="stVal" bType="Enum" type="BehaviourKind" fc="ST" dchg="true"><Val>on</Val></DA><DA name="q" bType="Quality" fc="ST" qchg="true"/><DA name="t" bType="Timestamp" fc="ST"/></DOType>
    <DOType id="Health" cdc="ENS"><DA name="stVal" bType="Enum" type="HealthKind" fc="ST" dchg="true"><Val>Ok</Val></DA><DA name="q" bType="Quality" fc="ST" qchg="true"/><DA name="t" bType="Timestamp" fc="ST"/></DOType>
    <DOType id="Single" cdc="SPS"><DA name="stVal" bType="BOOLEAN" fc="ST" dchg="true"/><DA name="q" bType="Quality" fc="ST" qchg="true"/><DA name="t" bType="Timestamp" fc="ST"/></DOType>
    <DOType id="PositionStatus" cdc="DPC"><DA name="stVal" bType="Dbpos" fc="ST" dchg="true"/><DA name="q" bType="Quality" fc="ST" qchg="true"/><DA name="t" bType="Timestamp" fc="ST"/><DA name="ctlModel" bType="Enum" type="ControlModel" fc="CF"><Val>status-only</Val></DA></DOType>
    <DOType id="PositionControl" cdc="DPC"><DA name="stVal" bType="Dbpos" fc="ST" dchg="true"/><DA name="q" bType="Quality" fc="ST" qchg="true"/><DA name="t" bType="Timestamp" fc="ST"/><DA name="stSeld" bType="BOOLEAN" fc="ST" dchg="true"/><DA name="ctlModel" bType="Enum" type="ControlModel" fc="CF"/><DA name="SBOw" bType="Struct" type="Operate" fc="CO"/><DA name="Oper" bType="Struct" type="Operate" fc="CO"/><DA name="Cancel" bType="Struct" type="Cancel" fc="CO"/></DOType>
    <DAType id="Origin"><BDA name="orCat" bType="Enum" type="OriginCategory"/><BDA name="orIdent" bType="Octet64"/></DAType>
    <DAType id="Operate"><BDA name="ctlVal" bType="BOOLEAN"/><BDA name="origin" bType="Struct" type="Origin"/><BDA name="ctlNum" bType="INT8U"/><BDA name="T" bType="Timestamp"/><BDA name="Test" bType="BOOLEAN"/><BDA name="Check" bType="Check"/></DAType>
    <DAType id="Cancel"><BDA name="ctlVal" bType="BOOLEAN"/><BDA name="origin" bType="Struct" type="Origin"/><BDA name="ctlNum" bType="INT8U"/><BDA name="T" bType="Timestamp"/><BDA name="Test" bType="BOOLEAN"/></DAType>
    <EnumType id="ControlModel"><EnumVal ord="0">status-only</EnumVal><EnumVal ord="1">direct-with-normal-security</EnumVal><EnumVal ord="2">sbo-with-normal-security</EnumVal><EnumVal ord="3">direct-with-enhanced-security</EnumVal><EnumVal ord="4">sbo-with-enhanced-security</EnumVal></EnumType>
    <EnumType id="BehaviourKind"><EnumVal ord="1">on</EnumVal><EnumVal ord="2">blocked</EnumVal><EnumVal ord="3">test</EnumVal><EnumVal ord="4">test/blocked</EnumVal><EnumVal ord="5">off</EnumVal></EnumType>
    <EnumType id="HealthKind"><EnumVal ord="1">Ok</EnumVal><EnumVal ord="2">Warning</EnumVal><EnumVal ord="3">Alarm</EnumVal></EnumType>
    <EnumType id="OriginCategory"><EnumVal ord="0">not-supported</EnumVal><EnumVal ord="1">bay-control</EnumVal><EnumVal ord="2">station-control</EnumVal><EnumVal ord="3">remote-control</EnumVal><EnumVal ord="4">automatic-bay</EnumVal><EnumVal ord="5">automatic-station</EnumVal><EnumVal ord="6">automatic-remote</EnumVal><EnumVal ord="7">maintenance</EnumVal><EnumVal ord="8">process</EnumVal></EnumType>
  </DataTypeTemplates>
</SCL>
