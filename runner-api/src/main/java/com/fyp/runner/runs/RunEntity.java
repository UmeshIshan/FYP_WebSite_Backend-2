package com.fyp.runner.runs;

import org.springframework.data.annotation.Id;
import org.springframework.data.mongodb.core.mapping.Document;

import java.time.Instant;

@Document("runs")
public class RunEntity {
  @Id
  public String id; // runId

  public String userId;
  public String userEmail;
  public String testName;

  public RunStatus status;

  public Instant startedAt;
  public Instant endedAt;
  public Long durationMs;

  public String errorMessage;

  /**
   * Healing metrics (best-effort) derived from log lines.
   *
   * healedEvents is kept for backward compatibility with earlier builds.
   */
  public long healedEvents;
  public long healedCount;
  public long nonHealedCount;

  public long runNumber;

  public RunEntity() {}
}
