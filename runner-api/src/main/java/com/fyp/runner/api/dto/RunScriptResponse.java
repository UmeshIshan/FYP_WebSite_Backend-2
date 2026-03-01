package com.fyp.runner.api.dto;

public class RunScriptResponse {
  public String runId;
  public String liveViewUrl;

  public RunScriptResponse(String runId, String liveViewUrl) {
    this.runId = runId;
    this.liveViewUrl = liveViewUrl;
  }
}
