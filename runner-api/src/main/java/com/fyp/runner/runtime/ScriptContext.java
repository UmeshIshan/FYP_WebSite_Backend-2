package com.fyp.runner.runtime;

import com.fyp.runner.ws.RunLogsWebSocketHandler;
import org.testng.asserts.SoftAssert;

public class ScriptContext {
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
    // Also print in backend console
    System.out.println(line);
    // Stream to frontend
    ws.sendLine(runId, line);
  }
}
