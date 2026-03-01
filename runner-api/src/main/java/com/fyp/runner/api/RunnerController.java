package com.fyp.runner.api;

import com.fyp.runner.api.dto.*;
import com.fyp.runner.service.ScriptRunnerService;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/runner")
@CrossOrigin(origins = "*")
public class RunnerController {

  private final ScriptRunnerService service;

  public RunnerController(ScriptRunnerService service) {
    this.service = service;
  }

  @PostMapping("/execute")
  public RunScriptResponse execute(@Valid @RequestBody RunScriptRequest req) {
    return service.start(req.testName, req.script);
  }
}
