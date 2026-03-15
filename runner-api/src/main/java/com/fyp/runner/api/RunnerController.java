package com.fyp.runner.api;

import com.fyp.runner.api.dto.*;
import com.fyp.runner.auth.User;
import com.fyp.runner.auth.UserRepository;
import com.fyp.runner.service.ScriptRunnerService;
import jakarta.validation.Valid;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/runner")
@CrossOrigin(origins = "*")
public class RunnerController {

  private final ScriptRunnerService service;
  private final UserRepository users;

  public RunnerController(ScriptRunnerService service, UserRepository users) {
    this.service = service;
    this.users = users;
  }

  @PostMapping("/execute")
  public RunScriptResponse execute(@Valid @RequestBody RunScriptRequest req) {
    String email = (String) SecurityContextHolder.getContext().getAuthentication().getPrincipal();
    User u = users.findByEmail(email).orElseThrow();
    return service.start(u.getId(), u.getEmail(), req.testName, req.script);
  }
}
