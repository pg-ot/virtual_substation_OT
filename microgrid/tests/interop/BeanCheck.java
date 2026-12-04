import com.beanit.iec61850bean.*;
import java.net.InetAddress;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * MMS checks of one bay IED using iec61850bean, a client that shares no code with
 * libIEC61850. Prints "CHECK name PASS|FAIL detail" lines.
 *
 * Arguments: host port iedName switchToOperate("CSWI2") blockedControl("CSWI1" or "-")
 *            [clock]   optional 6th argument: report XCBR1.Pos.t's delta from wall
 *                      clock, for the clock-skew test hook (log-correlation exercise)
 */
public class BeanCheck {
  static boolean failed;

  static void check(String name, boolean ok, String detail) {
    failed |= !ok;
    System.out.println("CHECK " + name + (ok ? " PASS " : " FAIL ") + detail.replace('\n', ' '));
  }

  static String text(ClientAssociation association, ServerModel model, String reference, Fc fc) throws Exception {
    FcModelNode node = (FcModelNode) model.findModelNode(reference, fc);
    association.getDataValues(node);
    BasicDataAttribute attribute = node.getBasicDataAttributes().get(0);
    if (attribute instanceof BdaDoubleBitPos) return ((BdaDoubleBitPos) attribute).getDoubleBitPos().toString();
    return attribute.getValueString();
  }

  static FcModelNode control(ServerModel model, String ied, String cswi) {
    return (FcModelNode) model.findModelNode(ied + "LD0/" + cswi + ".Pos", Fc.CO);
  }

  static void fill(ConstructedDataAttribute command, boolean close, java.time.Instant time) {
    ((BdaBoolean) command.getChild("ctlVal")).setValue(close);
    ConstructedDataAttribute origin = (ConstructedDataAttribute) command.getChild("origin");
    ((BdaInt8) origin.getChild("orCat")).setValue((byte) 2);
    ((BdaOctetString) origin.getChild("orIdent")).setValue("beancheck".getBytes());
    ((BdaInt8U) command.getChild("ctlNum")).setValue((short) 1);
    ((BdaTimestamp) command.getChild("T")).setInstant(time);
  }

  /** Select-with-value followed by operate. Returns null on success or the refusal. */
  static String selectOperate(ClientAssociation association, FcModelNode node, boolean close) {
    try {
      java.time.Instant time = java.time.Instant.now();
      ConstructedDataAttribute select = (ConstructedDataAttribute) node.getChild("SBOw");
      fill(select, close, time);
      association.setDataValues(select);
      ConstructedDataAttribute operate = (ConstructedDataAttribute) node.getChild("Oper");
      fill(operate, close, time);
      association.setDataValues(operate);
      return null;
    } catch (Exception e) {
      return e.getClass().getSimpleName() + " " + e.getMessage();
    }
  }

  public static void main(String[] args) throws Exception {
    String host = args[0];
    int port = Integer.parseInt(args[1]);
    String ied = args[2], operable = args[3], blocked = args[4];
    final List<Report> reports = new CopyOnWriteArrayList<>();
    ClientAssociation association = new ClientSap().associate(InetAddress.getByName(host), port, null,
        new ClientEventListener() {
          public void newReport(Report report) { reports.add(report); }
          public void associationClosed(java.io.IOException e) {}
        });
    try {
      ServerModel model = association.retrieveModel();
      check("model", model.getChild(ied + "LD0") != null, "logical device " + ied + "LD0");
      association.getAllDataValues();
      check("read-all", true, "all data values read");
      String position = text(association, model, ied + "LD0/XCBR1.Pos.stVal", Fc.ST);
      check("read-position", position.equals("ON") || position.equals("OFF"), "XCBR1.Pos=" + position);
      String ctlModel = text(association, model, ied + "LD0/" + operable + ".Pos.ctlModel", Fc.CF);
      check("ctl-model", ctlModel.equals("4"), "ctlModel=" + ctlModel);
      association.updateDataSets();

      if (args.length > 5 && args[5].equals("clock")) {
        BdaTimestamp timestamp = (BdaTimestamp) model.findModelNode(ied + "LD0/XCBR1.Pos.t", Fc.ST);
        association.getDataValues(timestamp);
        long deltaMs = timestamp.getInstant().toEpochMilli() - System.currentTimeMillis();
        check("clock-skew", true, "delta_ms=" + deltaMs);
      }

      Brcb brcb = model.getBrcb(ied + "LD0/LLN0.brcbStatus02");
      check("brcb-present", brcb != null, "brcbStatus02");
      if (brcb != null) {
        association.getRcbValues(brcb);
        association.enableReporting(brcb);
        association.startGi(brcb);
        Thread.sleep(1500);
        check("report-gi", !reports.isEmpty(), reports.size() + " report(s)");
      }

      FcModelNode node = control(model, ied, operable);
      String statusRef = ied + "LD0/" + (operable.equals("CSWI1") ? "XCBR1" : ied.equals("MICRO_IN") ? "XSWI1" : "XCBR2")
          + ".Pos.stVal";

      String initial = text(association, model, statusRef, Fc.ST);
      boolean directRefused;
      try {
        ConstructedDataAttribute operate = (ConstructedDataAttribute) node.getChild("Oper");
        fill(operate, !initial.equals("ON"), java.time.Instant.now());
        association.setDataValues(operate);
        directRefused = false;
      } catch (ServiceError e) {
        directRefused = true;
      }
      Thread.sleep(500);
      check("operate-without-select-refused",
          directRefused && text(association, model, statusRef, Fc.ST).equals(initial), "position stayed " + initial);

      boolean clockOnly = args.length > 5 && args[5].equals("clock");
      if (!operable.equals("-") && ied.equals("TRANSFORMER") && !clockOnly) {
        int before = reports.size();
        String error = selectOperate(association, node, false);
        Thread.sleep(1500);
        String after = text(association, model, statusRef, Fc.ST);
        check("sbo-open", error == null && after.equals("OFF"), "error=" + error + " position=" + after);
        check("report-on-change", reports.size() > before, (reports.size() - before) + " new report(s)");
        error = selectOperate(association, node, true);
        Thread.sleep(1500);
        after = text(association, model, statusRef, Fc.ST);
        check("sbo-close", error == null && after.equals("ON"), "error=" + error + " position=" + after);
      }

      if (!blocked.equals("-")) {
        String error = selectOperate(association, control(model, ied, blocked), true);
        Thread.sleep(800);
        String after = text(association, model, ied + "LD0/XCBR1.Pos.stVal", Fc.ST);
        check("interlocked-close-refused", error != null && after.equals("OFF"), "refusal=" + error);
      }

      boolean writeRefused;
      try {
        BdaDoubleBitPos status = (BdaDoubleBitPos) model.findModelNode(ied + "LD0/XCBR1.Pos.stVal", Fc.ST);
        status.setDoubleBitPos(BdaDoubleBitPos.DoubleBitPos.ON);
        association.setDataValues(status);
        writeRefused = false;
      } catch (ServiceError e) {
        writeRefused = true;
      }
      check("status-write-refused", writeRefused, "XCBR1.Pos.stVal is not writable");
    } finally {
      association.close();
    }
    System.exit(failed ? 1 : 0);
  }
}
