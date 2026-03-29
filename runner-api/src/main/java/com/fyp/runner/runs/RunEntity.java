package com.fyp.runner.runs;

import org.springframework.data.annotation.Id;
import org.springframework.data.mongodb.core.mapping.Document;

import java.time.Instant;

//Represents a single test run stored in the MongoDB "runs" collection.

@Document("runs")
public class RunEntity {
  @Id
  public String id;

  public String userId;
  public String userEmail;
  public String testName;

  public RunStatus status;

  public Instant startedAt;
  public Instant endedAt;
  public Long durationMs;

  public String errorMessage;

  // Healing metrics — counted from log lines during execution
  public long healedEvents;
  public long healedCount;
  public long nonHealedCount;

  public long runNumber;

  public RunEntity() {}
}
