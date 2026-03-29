package com.fyp.runner.runtime;

import com.fyp.qa.base.RunLogContext;
import com.fyp.runner.ws.RunLogsWebSocketHandler;
import org.testng.asserts.SoftAssert;

public class ScriptContext {

  // The browser action helper - the script calls driver
  public final ScriptDriver driver;
  public final SoftAssert softAssert = new SoftAssert();

  private final String runId;
  private final RunLogsWebSocketHandler ws;

  public ScriptContext(String runId, ScriptDriver driver, RunLogsWebSocketHandler ws) {
    this.runId = runId;
    this.driver = driver;
    this.ws = ws;
  }

  public void log(String line) {
    // Print to the backend server console for debugging
    System.out.println(line);

    // Try to send through the framework log bridge to save in db and stream to UI
    try {
      RunLogContext.log(line);
      return;
    } catch (Exception ignored) {}

   // If the framework bridge is not available, send directly over WebSocket
    ws.sendLine(runId, line);
  }
}
