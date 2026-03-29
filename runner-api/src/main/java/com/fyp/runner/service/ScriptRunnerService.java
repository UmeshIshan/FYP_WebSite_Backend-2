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

// The core service that executes user-written test scripts.
@Service
public class ScriptRunnerService extends TestBase {

  // Thread pool that runs test scripts in the background
  private final ExecutorService exec = Executors.newCachedThreadPool();
  private final JaninoScriptCompiler compiler = new JaninoScriptCompiler();
  private final RunLogsWebSocketHandler ws;
  private final RunPersistenceService persistence;

  // URL of the Selenium Grid — where the Chrome browser runs inside Docker
  @Value("${SELENIUM_REMOTE_URL:http://localhost:4444/wd/hub}")
  private String seleniumRemoteUrl;

  // URL of the noVNC live stream 
  @Value("${LIVE_VIEW_URL:http://localhost:7900/?autoconnect=1&resize=scale&password=secret}")
  private String liveViewUrl;

  public ScriptRunnerService(RunLogsWebSocketHandler ws, RunPersistenceService persistence) {
    this.ws = ws;
    this.persistence = persistence;
  }

  //Starts a test script execution for a specific user.
  public RunScriptResponse start(String userId, String userEmail, String testName, String script) {
    String runId = "run_" + UUID.randomUUID();

    // Create RUNNING run record immediately on db
    persistence.createRun(runId, userId, userEmail, testName);

    // Frontend connects to WS using runId
    exec.submit(() -> {
      WebDriver driver = null;
      long startNs = System.nanoTime();
      RunStatus status = RunStatus.PASSED;
      String errorMessage = null;

      try {
        // Bridge framework logs -> UI WebSocket + MongoDB
        RunLogContext.set(line -> {
          try { ws.sendLine(runId, line); } catch (Exception ignored) {}
          try { persistence.appendLog(runId, line); } catch (Exception ignored) {}
        });

        // Create RemoteWebDriver (runs inside Selenium Grid container)
        ChromeOptions options = new ChromeOptions();
        options.addArguments("--window-size=1920,1080"); // ensure full-size viewport in VNC
        options.addArguments("--disable-dev-shm-usage");
        options.addArguments("--no-sandbox");

        driver = new RemoteWebDriver(new URL(seleniumRemoteUrl), options);

        // Give the automation framework access to this browser session
        TestBase.setExternalDriver(driver);

        // Get the webUI helper from the framework
        UIActionBase webUI = this.webUI;

        // Create the context object that the user's script will use
        ScriptDriver scriptDriver = new ScriptDriver(driver, webUI);
        ScriptContext ctx = new ScriptContext(runId, scriptDriver, ws);

        // Log the start marker
        ctx.log(">>> TEST START: " + testName);

        // Compile the user's Java snippet into real bytecode and run it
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
        // Clear the log bridge so it doesn't leak into the next run
        RunLogContext.clear();

        // Close the Chrome browser session in Selenium Grid
        try {
          if (driver != null) driver.quit();
        } catch (Exception ignored) {}

        // Calculate how long the test took and save the final result to MongoDB
        long durationMs = (System.nanoTime() - startNs) / 1_000_000;
        try {
          persistence.finalizeRun(runId, status, durationMs, errorMessage);
        } catch (Exception ignored) {}
      }
    });

    // to open the WebSocket and start receiving live log lines
    return new RunScriptResponse(runId, liveViewUrl);
  }
}
