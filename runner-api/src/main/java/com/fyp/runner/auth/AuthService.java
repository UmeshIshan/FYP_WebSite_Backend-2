package com.fyp.runner.auth;

import com.fyp.runner.auth.dto.AuthResponse;
import com.fyp.runner.auth.dto.LoginRequest;
import com.fyp.runner.auth.dto.RegisterRequest;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Service;

@Service
public class AuthService {

  private final UserRepository repo;
  private final BCryptPasswordEncoder encoder;
  private final JwtService jwtService;

  public AuthService(UserRepository repo, BCryptPasswordEncoder encoder, JwtService jwtService) {
    this.repo = repo;
    this.encoder = encoder;
    this.jwtService = jwtService;
  }

  public AuthResponse register(RegisterRequest req) {
    if (repo.existsByEmail(req.email)) {
      throw new IllegalArgumentException("Email already registered");
    }
    String hash = encoder.encode(req.password);
    repo.save(new User(req.email, hash));
    // After sign up, frontend will redirect user to login screen.
    return new AuthResponse(null, req.email, "Account created. Please login.");
  }

  public AuthResponse login(LoginRequest req) {
    User user = repo.findByEmail(req.email)
        .orElseThrow(() -> new IllegalArgumentException("Invalid credentials"));

    if (!encoder.matches(req.password, user.getPasswordHash())) {
      throw new IllegalArgumentException("Invalid credentials");
    }

    String token = jwtService.generateToken(user.getEmail());
    return new AuthResponse(token, user.getEmail(), "Login successful");
  }
}
