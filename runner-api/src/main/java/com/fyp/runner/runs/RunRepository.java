package com.fyp.runner.runs;

import org.springframework.data.mongodb.repository.MongoRepository;

import java.util.List;

public interface RunRepository extends MongoRepository<RunEntity, String> {
  long countByUserId(String userId);
  long countByUserIdAndStatus(String userId, RunStatus status);
  List<RunEntity> findTop10ByUserIdOrderByStartedAtDesc(String userId);
  long countByUserIdAndHealedEventsGreaterThan(String userId, long threshold);
}
