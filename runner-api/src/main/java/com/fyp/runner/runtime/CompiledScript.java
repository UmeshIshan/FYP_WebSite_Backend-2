package com.fyp.runner.runtime;

public interface CompiledScript {
  void run(ScriptContext ctx) throws Exception;
}