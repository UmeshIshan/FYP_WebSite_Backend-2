package com.fyp.runner.runtime;

import org.codehaus.janino.SimpleCompiler;

// Compiles user-written Java code snippets into real executable Java classes at runtime.

public class JaninoScriptCompiler {

  public CompiledScript compile(String scriptBody) {
    try {
      String className = "UserScript_" + System.nanoTime();

      String source =
        "package com.fyp.runner.generated;\n" +
        "import com.fyp.runner.runtime.*;\n" +
        "import org.testng.asserts.SoftAssert;\n" +
        "public class " + className + " implements CompiledScript {\n" +
        "  @Override public void run(ScriptContext ctx) throws Exception {\n" +
        "    ScriptDriver driver = ctx.driver;\n" +
        "    SoftAssert softAssert = ctx.softAssert;\n" +
        "    " + scriptBody + "\n" +
        "  }\n" +
        "}\n";

      SimpleCompiler c = new SimpleCompiler();
      c.cook(source);
      Class<?> clazz = c.getClassLoader().loadClass("com.fyp.runner.generated." + className);
      return (CompiledScript) clazz.getDeclaredConstructor().newInstance();
    } catch (Exception e) {
      throw new RuntimeException("Script compile failed: " + e.getMessage(), e);
    }
  }
}
