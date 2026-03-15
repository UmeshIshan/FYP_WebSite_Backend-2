package com.fyp.runner.runs;

import org.springframework.data.mongodb.repository.MongoRepository;

public interface RunLogRepository extends MongoRepository<RunLogEntity, String> {
  long countByUserIdAndHealedEventTrue(String userId);
}
