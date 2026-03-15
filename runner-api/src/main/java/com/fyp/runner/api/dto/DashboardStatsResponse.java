package com.fyp.runner.api.dto;

import com.fyp.runner.runs.RunEntity;
import java.util.List;

public class DashboardStatsResponse {
  public long totalRuns;
  public double passRate;
  public double healingRate;
  // Frontend expects seconds
  public double avgExecutionTimeSec;

  public long passedRuns;
  public long failedRuns;

  // Values used by the Healing vs Non-Healed bar chart
  public long healed;
  public long nonHealed;

  // Kept for backward compatibility / debugging
  public long healedRuns;
  public long nonHealedRuns;

  // Healing event totals across recent runs
  public long healedCountTotal;
  public long nonHealedCountTotal;

  public List<RunEntity> recentRuns;
}
