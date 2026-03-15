package com.fyp.runner.auth.dto;

public class AuthResponse {
  public String token;
  public String email;
  public String message;

  public AuthResponse(String token, String email, String message) {
    this.token = token;
    this.email = email;
    this.message = message;
  }
}
