package com.fyp.runner.api;

import com.fyp.runner.api.dto.DashboardStatsResponse;
import com.fyp.runner.auth.User;
import com.fyp.runner.auth.UserRepository;
import com.fyp.runner.runs.RunPersistenceService;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/dashboard")
@CrossOrigin(origins = "*")
public class DashboardController {

  private final RunPersistenceService persistence;
  private final UserRepository users;

  public DashboardController(RunPersistenceService persistence, UserRepository users) {
    this.persistence = persistence;
    this.users = users;
  }

  @GetMapping("/stats")
  public DashboardStatsResponse stats() {
    String email = (String) SecurityContextHolder.getContext().getAuthentication().getPrincipal();
    User u = users.findByEmail(email).orElseThrow();

    RunPersistenceService.DashboardStats s = persistence.buildUserStats(u.getId());

    DashboardStatsResponse r = new DashboardStatsResponse();
    r.totalRuns = s.totalRuns;
    r.passRate = s.passRate;
    r.healingRate = s.healingRate;
    r.avgExecutionTimeSec = s.avgExecutionTimeMs / 1000.0;

    r.passedRuns = s.passedRuns;
    r.failedRuns = s.failedRuns;

    // Backward-compatible fields
    r.healedRuns = s.healedRuns;
    r.nonHealedRuns = s.nonHealedRuns;

    // Totals used by UI
    r.healedCountTotal = s.healedCountTotal;
    r.nonHealedCountTotal = s.nonHealedCountTotal;
    r.healed = s.healedCountTotal;
    r.nonHealed = s.nonHealedCountTotal;

    r.recentRuns = s.recentRuns;
    return r;
  }
}
