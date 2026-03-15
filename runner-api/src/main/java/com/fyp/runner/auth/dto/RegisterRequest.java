package com.fyp.runner.auth.dto;

import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;

public class RegisterRequest {
  @Email @NotBlank
  public String email;

  @NotBlank
  public String password;
}
