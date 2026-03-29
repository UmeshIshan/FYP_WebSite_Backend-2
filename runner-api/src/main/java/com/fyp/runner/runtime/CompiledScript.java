package com.fyp.runner.runtime;

//Interface that every compiled user script must implement.

public interface CompiledScript {
  void run(ScriptContext ctx) throws Exception;
}