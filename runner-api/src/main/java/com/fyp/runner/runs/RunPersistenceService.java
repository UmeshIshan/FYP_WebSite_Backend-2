package com.fyp.runner.runs;

import org.springframework.data.mongodb.core.MongoTemplate;
import org.springframework.data.mongodb.core.query.Criteria;
import org.springframework.data.mongodb.core.query.Query;
import org.springframework.data.mongodb.core.query.Update;
import org.springframework.data.mongodb.core.aggregation.Aggregation;
import org.springframework.data.mongodb.core.aggregation.AggregationResults;
import org.springframework.stereotype.Service;

import java.time.Instant;
import java.util.List;
import java.util.regex.Pattern;

//Service responsible for all MongoDB read and write operations related to test runs.

@Service
public class RunPersistenceService {

  private final RunRepository runs;
  private final RunLogRepository logs;
  private final MongoTemplate mongo;

  // IMPORTANT: Count healing outcomes ONLY once per locator attempt.
  // Your framework emits multiple HEAL(...) lines (start/returned/response/accepted/retry success).
  // We should increment counters ONLY on the final decision lines:
  //   - "... accepted | ..."  -> healedCount++
  //   - "... rejected | ..."  -> nonHealedCount++
  private static final Pattern HEAL_ACCEPT_PATTERN =
    Pattern.compile("(?i)\\bheal\\([^)]*\\).*\\baccepted\\b");

private static final Pattern HEAL_REJECT_PATTERN =
    Pattern.compile("(?i)\\bheal\\([^)]*\\).*\\brejected\\b");

  // “Any heal-related” flag for logs (UI highlighting). Keep broad, but do NOT use it to increment counters.
  private static final Pattern HEAL_ANY_PATTERN = Pattern.compile(
      "(?i)(\\bheal\\()|(/heal\\b|post\\s*/heal|healed xpath|return healed xpath|healed locator|healing\\b)");

  public RunPersistenceService(RunRepository runs, RunLogRepository logs, MongoTemplate mongo) {
    this.runs = runs;
    this.logs = logs;
    this.mongo = mongo;
  }

  public void createRun(String runId, String userId, String userEmail, String testName) {
    RunEntity r = new RunEntity();
    r.id = runId;
    r.userId = userId;
    r.userEmail = userEmail;
    r.testName = testName;
    r.status = RunStatus.RUNNING;
    r.startedAt = Instant.now();
    r.healedEvents = 0;
    r.healedCount = 0;
    r.nonHealedCount = 0;

    long next = runs.countByUserId(userId) + 1;
    r.runNumber = next;

    runs.save(r);
  }

  public void appendLog(String runId, String line) {
    RunEntity r = runs.findById(runId).orElse(null);
    if (r == null) return;

    boolean healAny = line != null && HEAL_ANY_PATTERN.matcher(line).find();
    boolean healAccepted = line != null && HEAL_ACCEPT_PATTERN.matcher(line).find();
    boolean healRejected = line != null && HEAL_REJECT_PATTERN.matcher(line).find();

    RunLogEntity l = new RunLogEntity();
    l.runId = runId;
    l.userId = r.userId;
    l.ts = Instant.now();
    l.line = line;
    // keep this boolean as a simple flag for UI highlighting
    l.healedEvent = healAny;
    logs.save(l);

    // Update counters on the run document (atomic increments)
    // IMPORTANT: increment ONLY once per healing attempt outcome.
    // Do NOT increment on "retry success" or "response" lines, otherwise healedCount inflates.
    if (healAccepted) {
      Query q = new Query(Criteria.where("_id").is(runId));
      mongo.updateFirst(q,new Update().inc("healedEvents", 1).inc("healedCount", 1),RunEntity.class);
    } else if (healRejected) {
      Query q = new Query(Criteria.where("_id").is(runId));
      mongo.updateFirst(q,new Update().inc("healedEvents", 1).inc("nonHealedCount", 1),RunEntity.class);
    }
  }

  public void finalizeRun(String runId, RunStatus status, long durationMs, String errorMessage) {
    Query q = new Query(Criteria.where("_id").is(runId));
    Update u = new Update()
        .set("status", status)
        .set("durationMs", durationMs)
        .set("endedAt", Instant.now())
        .set("errorMessage", errorMessage);
    mongo.updateFirst(q, u, RunEntity.class);
  }

  public DashboardStats buildUserStats(String userId) {
    long total = runs.countByUserId(userId);
    long passed = runs.countByUserIdAndStatus(userId, RunStatus.PASSED);
    long failed = runs.countByUserIdAndStatus(userId, RunStatus.FAILED);

    // Aggregate healing counts across runs (more accurate than “runs with healing”) for charts.
    // We still also expose healedRuns/nonHealedRuns based on whether a run had any healing event.
    long healedRuns = runs.countByUserIdAndHealedEventsGreaterThan(userId, 0);
    long nonHealedRuns = Math.max(0, total - healedRuns);

    long healedCountTotal = 0;
    long nonHealedCountTotal = 0;

    List<RunEntity> recent = runs.findTop10ByUserIdOrderByStartedAtDesc(userId);

    // Aggregate healing counts across ALL runs for the user (not just recent)
    try {
      Aggregation agg = Aggregation.newAggregation(
          Aggregation.match(Criteria.where("userId").is(userId)),
          Aggregation.group().sum("healedCount").as("healed")
              .sum("nonHealedCount").as("nonHealed")
      );
      AggregationResults<HealAgg> out = mongo.aggregate(agg, "runs", HealAgg.class);
      HealAgg a = out.getUniqueMappedResult();
      if (a != null) {
        healedCountTotal = a.healed;
        nonHealedCountTotal = a.nonHealed;
      }
    } catch (Exception ignored) {
      // Fallback to summing recent runs only
      for (RunEntity rr : recent) {
        healedCountTotal += rr.healedCount;
        nonHealedCountTotal += rr.nonHealedCount;
      }
    }

    // Avg execution time across ALL completed runs for the user (more stable than recent-only)
    double avgMs = 0;
    try {
      Aggregation aggAvg = Aggregation.newAggregation(
          Aggregation.match(Criteria.where("userId").is(userId).and("durationMs").ne(null)),
          Aggregation.group().avg("durationMs").as("avg")
      );
      AggregationResults<AvgAgg> out = mongo.aggregate(aggAvg, "runs", AvgAgg.class);
      AvgAgg a = out.getUniqueMappedResult();
      if (a != null) avgMs = a.avg;
    } catch (Exception ignored) {
      long sum = 0;
      long countDur = 0;
      for (RunEntity rr : recent) {
        if (rr.durationMs != null) {
          sum += rr.durationMs;
          countDur++;
        }
      }
      avgMs = countDur == 0 ? 0 : (sum * 1.0 / countDur);
    }

    double passRate = total == 0 ? 0.0 : (passed * 100.0 / total);
    long denom = healedCountTotal + nonHealedCountTotal;
    double healingRate = denom == 0 ? 0.0 : (healedCountTotal * 100.0 / denom);

    DashboardStats s = new DashboardStats();
    s.totalRuns = total;
    s.passedRuns = passed;
    s.failedRuns = failed;
    s.healedRuns = healedRuns;
    s.nonHealedRuns = nonHealedRuns;

    // expose event totals for charts
    s.healedCountTotal = healedCountTotal;
    s.nonHealedCountTotal = nonHealedCountTotal;
    s.passRate = passRate;
    s.healingRate = healingRate;
    s.avgExecutionTimeMs = avgMs;
    s.recentRuns = recent;
    return s;
  }

  public static class DashboardStats {
    public long totalRuns;
    public long passedRuns;
    public long failedRuns;
    public long healedRuns;
    public long nonHealedRuns;

    public long healedCountTotal;
    public long nonHealedCountTotal;
    public double passRate;
    public double healingRate;
    public double avgExecutionTimeMs;
    public List<RunEntity> recentRuns;
  }

  // Used for MongoDB aggregation mapping
  private static class HealAgg {
    public long healed;
    public long nonHealed;
  }

  private static class AvgAgg {
    public double avg;
  }
}
