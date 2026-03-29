package com.fyp.runner.runs;

import org.springframework.data.annotation.Id;
import org.springframework.data.mongodb.core.mapping.Document;

import java.time.Instant;

// Represents a single log line from a test run, stored in the "run_logs" MongoDB collection.

@Document("run_logs")
public class RunLogEntity {
  @Id
  public String id;

  public String runId;
  public String userId;
  public Instant ts;
  public String line;
  public boolean healedEvent;

  public RunLogEntity() {}
}
