package com.fyp.runner.api.dto;

public class RunScriptResponse {
   // Unique ID for this test run
  public String runId;

  // URL of the live browser stream
  public String liveViewUrl;

  public RunScriptResponse(String runId, String liveViewUrl) {
    this.runId = runId;
    this.liveViewUrl = liveViewUrl;
  }
}
