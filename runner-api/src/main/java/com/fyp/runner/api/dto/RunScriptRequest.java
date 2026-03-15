package com.fyp.runner.api.dto;

import jakarta.validation.constraints.NotBlank;

public class RunScriptRequest {
  @NotBlank public String testName;
  @NotBlank public String script;
}