package com.fyp.runner.ws;

import org.springframework.stereotype.Component;
import org.springframework.web.socket.*;
import org.springframework.web.socket.handler.TextWebSocketHandler;

import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CopyOnWriteArrayList;

@Component
public class RunLogsWebSocketHandler extends TextWebSocketHandler {

  private final ConcurrentHashMap<String, CopyOnWriteArrayList<WebSocketSession>> sessionsByRun =
      new ConcurrentHashMap<>();

  @Override
  public void afterConnectionEstablished(WebSocketSession session) throws Exception {
    String path = session.getUri().getPath(); // /ws/runs/{runId}/logs
    String runId = path.split("/")[3];
    sessionsByRun.computeIfAbsent(runId, k -> new CopyOnWriteArrayList<>()).add(session);
  }

  @Override
  public void afterConnectionClosed(WebSocketSession session, CloseStatus status) throws Exception {
    sessionsByRun.values().forEach(list -> list.remove(session));
  }

  public void sendLine(String runId, String line) {
    var list = sessionsByRun.get(runId);
    if (list == null) return;

    for (WebSocketSession s : list) {
      try {
        if (s.isOpen()) s.sendMessage(new TextMessage(line));
      } catch (Exception ignored) {}
    }
  }
}
