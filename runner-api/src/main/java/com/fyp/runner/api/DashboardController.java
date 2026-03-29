package com.fyp.runner.api;

import com.fyp.runner.api.dto.DashboardStatsResponse;
import com.fyp.runner.auth.User;
import com.fyp.runner.auth.UserRepository;
import com.fyp.runner.runs.RunPersistenceService;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.bind.annotation.*;

//REST controller that provides statistics for the Dashboard page.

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

  //Returns all statistics for the logged-in user

  @GetMapping("/stats")
  public DashboardStatsResponse stats() {
    // Identify who is making the request using their JWT token
    String email = (String) SecurityContextHolder.getContext().getAuthentication().getPrincipal();
    User u = users.findByEmail(email).orElseThrow();

    // Fetch all aggregated stats for this user from MongoDB
    RunPersistenceService.DashboardStats s = persistence.buildUserStats(u.getId());

    DashboardStatsResponse r = new DashboardStatsResponse();
    r.totalRuns = s.totalRuns;
    r.passRate = s.passRate;
    r.healingRate = s.healingRate;
    r.avgExecutionTimeSec = s.avgExecutionTimeMs / 1000.0;

    r.passedRuns = s.passedRuns;
    r.failedRuns = s.failedRuns;

    // Healing event totals used by the bar chart on the dashboard
    r.healedCountTotal = s.healedCountTotal;
    r.nonHealedCountTotal = s.nonHealedCountTotal;
    r.healed = s.healedCountTotal;
    r.nonHealed = s.nonHealedCountTotal;

    r.recentRuns = s.recentRuns;
    return r;
  }
}
