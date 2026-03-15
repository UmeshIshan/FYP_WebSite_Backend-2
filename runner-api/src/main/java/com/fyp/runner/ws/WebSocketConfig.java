package com.fyp.runner.ws;

import org.springframework.context.annotation.Configuration;
import org.springframework.web.socket.config.annotation.*;

@Configuration
@EnableWebSocket
public class WebSocketConfig implements WebSocketConfigurer {
  private final RunLogsWebSocketHandler handler;

  public WebSocketConfig(RunLogsWebSocketHandler handler) {
    this.handler = handler;
  }

  @Override
  public void registerWebSocketHandlers(WebSocketHandlerRegistry registry) {
    registry.addHandler(handler, "/ws/runs/{runId}/logs")
            .setAllowedOrigins("*");
  }
}
