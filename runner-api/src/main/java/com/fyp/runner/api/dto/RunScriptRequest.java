package com.fyp.runner.api.dto;

import jakarta.validation.constraints.NotBlank;

public class RunScriptRequest {
  // The name the user gave to this test run
  @NotBlank public String testName;

  // The Java/Selenium script the user wrote in the IDE panel
  @NotBlank public String script;
}