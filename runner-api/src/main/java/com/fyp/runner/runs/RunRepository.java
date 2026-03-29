package com.fyp.runner.runs;

import org.springframework.data.mongodb.repository.MongoRepository;

import java.util.List;

public interface RunRepository extends MongoRepository<RunEntity, String> {

  // Count how many runs a specific user has ever made
  long countByUserId(String userId);
  
  // Count how many runs a user has with a specific status
  long countByUserIdAndStatus(String userId, RunStatus status);

  // Get the 10 most recent runs for a user.
  List<RunEntity> findTop10ByUserIdOrderByStartedAtDesc(String userId);

  // Count how many runs had at least one healing event
  long countByUserIdAndHealedEventsGreaterThan(String userId, long threshold);
}
