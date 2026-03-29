package com.fyp.runner.runs;

import org.springframework.data.mongodb.repository.MongoRepository;

//Database access layer for the "run_logs" MongoDB collection.

public interface RunLogRepository extends MongoRepository<RunLogEntity, String> {

}
