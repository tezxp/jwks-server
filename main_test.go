package main

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"
)

// TestJWKSEndpointReturnsValidKeys tests that /jwks returns non-expired keys
func TestJWKSEndpointReturnsValidKeys(t *testing.T) {
	// Reset server
	testServer := NewJWKSServer()

	// Generate a valid key
	keyPair, err := testServer.generateRSAKeyPair(1 * time.Hour)
	if err != nil {
		t.Fatalf("Failed to generate key pair: %v", err)
	}

	// Create request to JWKS endpoint
	req := httptest.NewRequest("GET", "/jwks", nil)
	w := httptest.NewRecorder()

	// Save current server, swap for test
	oldServer := server
	server = testServer
	defer func() { server = oldServer }()

	jwksHandler(w, req)

	if w.Code != http.StatusOK {
		t.Errorf("Expected status 200, got %d", w.Code)
	}

	var jwks JWKS
	if err := json.NewDecoder(w.Body).Decode(&jwks); err != nil {
		t.Fatalf("Failed to decode response: %v", err)
	}

	if len(jwks.Keys) != 1 {
		t.Errorf("Expected 1 key, got %d", len(jwks.Keys))
	}

	if jwks.Keys[0].Kid != keyPair.Kid {
		t.Errorf("Expected kid %s, got %s", keyPair.Kid, jwks.Keys[0].Kid)
	}
}

// TestJWKSEndpointDoesNotReturnExpiredKeys tests that expired keys are not returned
func TestJWKSEndpointDoesNotReturnExpiredKeys(t *testing.T) {
	testServer := NewJWKSServer()

	// Generate a valid key
	if _, err := testServer.generateRSAKeyPair(1 * time.Hour); err != nil {
		t.Fatalf("Failed to generate valid key pair: %v", err)
	}

	// Generate an expired key
	if _, err := testServer.generateRSAKeyPair(-1 * time.Second); err != nil {
		t.Fatalf("Failed to generate expired key pair: %v", err)
	}

	req := httptest.NewRequest("GET", "/jwks", nil)
	w := httptest.NewRecorder()

	oldServer := server
	server = testServer
	defer func() { server = oldServer }()

	jwksHandler(w, req)

	var jwks JWKS
	if err := json.NewDecoder(w.Body).Decode(&jwks); err != nil {
		t.Fatalf("Failed to decode response: %v", err)
	}

	if len(jwks.Keys) != 1 {
		t.Errorf("Expected 1 key (only valid), got %d", len(jwks.Keys))
	}
}

// TestJWKSEndpointOnlyAllowsGET tests that only GET requests are allowed
func TestJWKSEndpointOnlyAllowsGET(t *testing.T) {
	req := httptest.NewRequest("POST", "/jwks", nil)
	w := httptest.NewRecorder()

	jwksHandler(w, req)

	if w.Code != http.StatusMethodNotAllowed {
		t.Errorf("Expected status 405, got %d", w.Code)
	}
}

// TestAuthEndpointIssuesToken tests that /auth issues a valid JWT
func TestAuthEndpointIssuesToken(t *testing.T) {
	testServer := NewJWKSServer()

	// Generate a valid key
	if _, err := testServer.generateRSAKeyPair(1 * time.Hour); err != nil {
		t.Fatalf("Failed to generate key pair: %v", err)
	}

	req := httptest.NewRequest("POST", "/auth", bytes.NewReader([]byte{}))
	w := httptest.NewRecorder()

	oldServer := server
	server = testServer
	defer func() { server = oldServer }()

	authHandler(w, req)

	if w.Code != http.StatusOK {
		t.Errorf("Expected status 200, got %d", w.Code)
	}

	var tokenResp TokenResponse
	if err := json.NewDecoder(w.Body).Decode(&tokenResp); err != nil {
		t.Fatalf("Failed to decode response: %v", err)
	}

	if tokenResp.Token == "" {
		t.Error("Expected non-empty token")
	}

	// Parse and validate token
	parsedToken, err := jwt.ParseWithClaims(
		tokenResp.Token,
		jwt.MapClaims{},
		func(token *jwt.Token) (interface{}, error) {
			// Get kid from header
			kid, ok := token.Header["kid"].(string)
			if !ok {
				t.Error("Expected kid in token header")
				return nil, nil
			}

			keyPair := server.getKeyByKid(kid)
			if keyPair == nil {
				t.Error("Could not find key with kid")
				return nil, nil
			}

			return keyPair.PublicKey, nil
		},
	)

	if err != nil {
		t.Errorf("Failed to parse token: %v", err)
	}

	if !parsedToken.Valid {
		t.Error("Token is not valid")
	}
}

// TestAuthEndpointWithExpiredParameter tests that expired parameter issues expired JWT
func TestAuthEndpointWithExpiredParameter(t *testing.T) {
	testServer := NewJWKSServer()

	// Generate a valid key
	if _, err := testServer.generateRSAKeyPair(1 * time.Hour); err != nil {
		t.Fatalf("Failed to generate valid key pair: %v", err)
	}

	// Generate an expired key
	if _, err := testServer.generateRSAKeyPair(-1 * time.Second); err != nil {
		t.Fatalf("Failed to generate expired key pair: %v", err)
	}

	req := httptest.NewRequest("POST", "/auth?expired=true", bytes.NewReader([]byte{}))
	w := httptest.NewRecorder()

	oldServer := server
	server = testServer
	defer func() { server = oldServer }()

	authHandler(w, req)

	if w.Code != http.StatusOK {
		t.Errorf("Expected status 200, got %d", w.Code)
	}

	var tokenResp TokenResponse
	if err := json.NewDecoder(w.Body).Decode(&tokenResp); err != nil {
		t.Fatalf("Failed to decode response: %v", err)
	}

	// Parse token to check expiry
	parsedToken, err := jwt.ParseWithClaims(
		tokenResp.Token,
		jwt.MapClaims{},
		func(token *jwt.Token) (interface{}, error) {
			kid, ok := token.Header["kid"].(string)
			if !ok {
				return nil, nil
			}
			keyPair := server.getKeyByKid(kid)
			if keyPair == nil {
				return nil, nil
			}
			return keyPair.PublicKey, nil
		},
	)

	if err == nil && parsedToken.Valid {
		// Token might be technically valid but should be expired
		claims := parsedToken.Claims.(jwt.MapClaims)
		exp := int64(claims["exp"].(float64))
		if exp > time.Now().Unix() {
			t.Error("Expected token to be expired")
		}
	}
}

// TestAuthEndpointOnlyAllowsPOST tests that only POST requests are allowed
func TestAuthEndpointOnlyAllowsPOST(t *testing.T) {
	req := httptest.NewRequest("GET", "/auth", nil)
	w := httptest.NewRecorder()

	authHandler(w, req)

	if w.Code != http.StatusMethodNotAllowed {
		t.Errorf("Expected status 405, got %d", w.Code)
	}
}

// TestKidInJWT tests that kid is present in JWT header
func TestKidInJWT(t *testing.T) {
	testServer := NewJWKSServer()

	keyPair, err := testServer.generateRSAKeyPair(1 * time.Hour)
	if err != nil {
		t.Fatalf("Failed to generate key pair: %v", err)
	}

	req := httptest.NewRequest("POST", "/auth", bytes.NewReader([]byte{}))
	w := httptest.NewRecorder()

	oldServer := server
	server = testServer
	defer func() { server = oldServer }()

	authHandler(w, req)

	var tokenResp TokenResponse
	json.NewDecoder(w.Body).Decode(&tokenResp)

	parsedToken, _ := jwt.ParseWithClaims(
		tokenResp.Token,
		jwt.MapClaims{},
		func(token *jwt.Token) (interface{}, error) {
			return testServer.getKeyByKid(keyPair.Kid).PublicKey, nil
		},
	)

	if kid, ok := parsedToken.Header["kid"].(string); !ok || kid == "" {
		t.Error("Expected kid in JWT header")
	}
}

// TestMultipleKeys tests that server can manage multiple keys
func TestMultipleKeys(t *testing.T) {
	testServer := NewJWKSServer()

	// Generate multiple keys
	for i := 0; i < 3; i++ {
		if _, err := testServer.generateRSAKeyPair(1 * time.Hour); err != nil {
			t.Fatalf("Failed to generate key pair %d: %v", i, err)
		}
	}

	req := httptest.NewRequest("GET", "/jwks", nil)
	w := httptest.NewRecorder()

	oldServer := server
	server = testServer
	defer func() { server = oldServer }()

	jwksHandler(w, req)

	var jwks JWKS
	json.NewDecoder(w.Body).Decode(&jwks)

	if len(jwks.Keys) != 3 {
		t.Errorf("Expected 3 keys, got %d", len(jwks.Keys))
	}
}

// TestKeyExpiry tests that key expiry is properly enforced
func TestKeyExpiry(t *testing.T) {
	testServer := NewJWKSServer()

	// Generate a key that expires very soon
	keyPair, err := testServer.generateRSAKeyPair(100 * time.Millisecond)
	if err != nil {
		t.Fatalf("Failed to generate key pair: %v", err)
	}

	req := httptest.NewRequest("GET", "/jwks", nil)
	w := httptest.NewRecorder()

	oldServer := server
	server = testServer
	defer func() { server = oldServer }()

	// Check key is present before expiry
	jwksHandler(w, req)
	var jwks JWKS
	json.NewDecoder(w.Body).Decode(&jwks)

	if len(jwks.Keys) != 1 {
		t.Error("Expected key to be present before expiry")
	}

	// Wait for key to expire
	time.Sleep(150 * time.Millisecond)

	// Check key is not present after expiry
	w = httptest.NewRecorder()
	req = httptest.NewRequest("GET", "/jwks", nil)
	jwksHandler(w, req)

	jwks = JWKS{}
	json.NewDecoder(w.Body).Decode(&jwks)

	if len(jwks.Keys) > 0 {
		t.Errorf("Expected key to expire, but still got %d keys", len(jwks.Keys))
	}
}

// TestJWKFormat tests that JWK response is in correct format
func TestJWKFormat(t *testing.T) {
	testServer := NewJWKSServer()

	if _, err := testServer.generateRSAKeyPair(1 * time.Hour); err != nil {
		t.Fatalf("Failed to generate key pair: %v", err)
	}

	req := httptest.NewRequest("GET", "/jwks", nil)
	w := httptest.NewRecorder()

	oldServer := server
	server = testServer
	defer func() { server = oldServer }()

	jwksHandler(w, req)

	var jwks JWKS
	json.NewDecoder(w.Body).Decode(&jwks)

	jwk := jwks.Keys[0]

	if jwk.Kty != "RSA" {
		t.Errorf("Expected kty='RSA', got %s", jwk.Kty)
	}

	if jwk.Alg != "RS256" {
		t.Errorf("Expected alg='RS256', got %s", jwk.Alg)
	}

	if jwk.Use != "sig" {
		t.Errorf("Expected use='sig', got %s", jwk.Use)
	}

	if jwk.N == "" {
		t.Error("Expected N (modulus) to be present")
	}

	if jwk.E == "" {
		t.Error("Expected E (exponent) to be present")
	}
}
