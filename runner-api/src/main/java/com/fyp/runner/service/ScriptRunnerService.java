package com.fyp.runner.service;

import com.fyp.runner.api.dto.RunScriptResponse;
import com.fyp.runner.runtime.*;
import com.fyp.runner.runs.RunPersistenceService;
import com.fyp.runner.runs.RunStatus;
import com.fyp.runner.ws.RunLogsWebSocketHandler;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.remote.RemoteWebDriver;
import org.openqa.selenium.chrome.ChromeOptions;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.net.URL;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

// IMPORTANT: import your existing framework TestBase/UIActionBase
import com.fyp.qa.base.TestBase;
import com.fyp.qa.base.UIActionBase;
import com.fyp.qa.base.RunLogContext;

@Service
public class ScriptRunnerService extends TestBase {

  private final ExecutorService exec = Executors.newCachedThreadPool();
  private final JaninoScriptCompiler compiler = new JaninoScriptCompiler();
  private final RunLogsWebSocketHandler ws;
  private final RunPersistenceService persistence;

  @Value("${SELENIUM_REMOTE_URL:http://localhost:4444/wd/hub}")
  private String seleniumRemoteUrl;

  @Value("${LIVE_VIEW_URL:http://localhost:7900/?autoconnect=1&resize=scale&password=secret}")
  private String liveViewUrl;

  public ScriptRunnerService(RunLogsWebSocketHandler ws, RunPersistenceService persistence) {
    this.ws = ws;
    this.persistence = persistence;
  }

  /**
   * Start an ad-hoc (IDE-style) script execution.
   * User-wise stats: we always persist the run under the authenticated user's MongoDB id.
   */
  public RunScriptResponse start(String userId, String userEmail, String testName, String script) {
    String runId = "run_" + UUID.randomUUID();

    // 1) Create RUNNING run record immediately
    persistence.createRun(runId, userId, userEmail, testName);

    // 2) Execute async (frontend connects to WS using runId)
    exec.submit(() -> {
      WebDriver driver = null;
      long startNs = System.nanoTime();
      RunStatus status = RunStatus.PASSED;
      String errorMessage = null;

      try {
        // 0) Bridge framework logs -> UI WebSocket + MongoDB (MUST be inside this thread)
        RunLogContext.set(line -> {
          try { ws.sendLine(runId, line); } catch (Exception ignored) {}
          try { persistence.appendLog(runId, line); } catch (Exception ignored) {}
        });

        // 1) Create RemoteWebDriver (runs inside Selenium Grid container)
        ChromeOptions options = new ChromeOptions();
        options.addArguments("--window-size=1920,1080"); // ensure full-size viewport in VNC
        options.addArguments("--disable-dev-shm-usage");
        options.addArguments("--no-sandbox");

        driver = new RemoteWebDriver(new URL(seleniumRemoteUrl), options);

        // 2) Inject this driver into your existing automation framework
        TestBase.setExternalDriver(driver);

        // UIActionBase is now bound to the SAME driver instance
        UIActionBase webUI = this.webUI;

        // 3) Create Script execution context (used by snippet scripts)
        ScriptDriver scriptDriver = new ScriptDriver(driver, webUI);
        ScriptContext ctx = new ScriptContext(runId, scriptDriver, ws);

        // 4) Execute the user-provided Java snippet
        ctx.log(">>> TEST START: " + testName);

        CompiledScript compiled = compiler.compile(script);
        compiled.run(ctx);

        ctx.log(">>> TEST END: " + testName);

        // Assert all soft assertions at the end
        ctx.softAssert.assertAll();

      } catch (Exception e) {
        status = RunStatus.FAILED;
        errorMessage = e.getMessage();
        try {
          RunLogContext.log(">>> TEST FAILED: " + e.getMessage());
        } catch (Exception ignored) {
          try { ws.sendLine(runId, ">>> TEST FAILED: " + e.getMessage()); } catch (Exception ignored2) {}
        }
        e.printStackTrace();

      } finally {
        // 5) Cleanup
        RunLogContext.clear();

        // Quit Selenium session cleanly
        try {
          if (driver != null) driver.quit();
        } catch (Exception ignored) {}

        long durationMs = (System.nanoTime() - startNs) / 1_000_000;
        try {
          persistence.finalizeRun(runId, status, durationMs, errorMessage);
        } catch (Exception ignored) {}
      }
    });

    // return immediately (frontend then connects to WS)
    return new RunScriptResponse(runId, liveViewUrl);
  }
}
