package com.fyp.runner.api;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

// health check endpoint for backend — GET /health.

@RestController
public class HealthController {

  @GetMapping("/health")
  public String health() {
    return "OK";
  }
}
