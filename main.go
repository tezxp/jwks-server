package main

import (
	"crypto/rand"
	"crypto/rsa"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"log"
	"math/big"
	"net/http"
	"sync"
	"time"

	"github.com/golang-jwt/jwt/v5"
	"github.com/google/uuid"
)

// KeyPair represents an RSA key pair with metadata
type KeyPair struct {
	Kid        string         // Key ID
	PublicKey  *rsa.PublicKey // Public key for verification
	PrivateKey *rsa.PrivateKey // Private key for signing
	ExpiresAt  time.Time      // Expiry timestamp
}

// JWKSServer manages the JWKS service
type JWKSServer struct {
	keys map[string]*KeyPair
	mu   sync.RWMutex
}

// JWK represents a single JSON Web Key in JWKS format
type JWK struct {
	Kid string `json:"kid"`
	Kty string `json:"kty"`
	N   string `json:"n"`
	E   string `json:"e"`
	Alg string `json:"alg"`
	Use string `json:"use"`
}

// JWKS represents the JSON Web Key Set response
type JWKS struct {
	Keys []JWK `json:"keys"`
}

// TokenResponse represents the JWT token response
type TokenResponse struct {
	Token string `json:"token"`
}

var server *JWKSServer

// NewJWKSServer creates a new JWKS server instance
func NewJWKSServer() *JWKSServer {
	return &JWKSServer{
		keys: make(map[string]*KeyPair),
	}
}

// generateRSAKeyPair generates an RSA key pair with kid and expiry
func (s *JWKSServer) generateRSAKeyPair(expiresIn time.Duration) (*KeyPair, error) {
	privateKey, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		return nil, fmt.Errorf("failed to generate RSA key: %w", err)
	}

	kid := uuid.New().String()
	expiresAt := time.Now().Add(expiresIn)

	keyPair := &KeyPair{
		Kid:        kid,
		PublicKey:  &privateKey.PublicKey,
		PrivateKey: privateKey,
		ExpiresAt:  expiresAt,
	}

	s.mu.Lock()
	defer s.mu.Unlock()
	s.keys[kid] = keyPair

	return keyPair, nil
}

// getValidKeys returns only non-expired keys
func (s *JWKSServer) getValidKeys() []*KeyPair {
	s.mu.RLock()
	defer s.mu.RUnlock()

	var validKeys []*KeyPair
	now := time.Now()

	for _, keyPair := range s.keys {
		if keyPair.ExpiresAt.After(now) {
			validKeys = append(validKeys, keyPair)
		}
	}

	return validKeys
}

// getKeyByKid retrieves a key by its kid (including expired keys)
func (s *JWKSServer) getKeyByKid(kid string) *KeyPair {
	s.mu.RLock()
	defer s.mu.RUnlock()
	return s.keys[kid]
}

// encodeBase64URL encodes bytes to base64url format (without padding)
func encodeBase64URL(data []byte) string {
	return base64.RawURLEncoding.EncodeToString(data)
}

// jwksHandler serves the JWKS endpoint - returns all non-expired keys
func jwksHandler(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	validKeys := server.getValidKeys()

	// Convert to JWK format
	var jwks JWKS
	for _, keyPair := range validKeys {
		jwk := keyPairToJWK(keyPair)
		jwks.Keys = append(jwks.Keys, jwk)
	}

	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(jwks)
}

// keyPairToJWK converts a KeyPair to JWK format
func keyPairToJWK(keyPair *KeyPair) JWK {
	return JWK{
		Kid: keyPair.Kid,
		Kty: "RSA",
		N:   encodeBase64URL(keyPair.PublicKey.N.Bytes()),
		E:   encodeBase64URL(big.NewInt(int64(keyPair.PublicKey.E)).Bytes()),
		Alg: "RS256",
		Use: "sig",
	}
}

// authHandler issues a JWT - responds to POST /auth
func authHandler(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	// Check for expired query parameter
	useExpired := r.URL.Query().Get("expired") != ""

	var keyPair *KeyPair

	if useExpired {
		// Find an expired key
		s := server
		s.mu.RLock()
		for _, kp := range s.keys {
			if time.Now().After(kp.ExpiresAt) {
				keyPair = kp
				break
			}
		}
		s.mu.RUnlock()

		if keyPair == nil {
			http.Error(w, "No expired keys available", http.StatusInternalServerError)
			return
		}
	} else {
		// Find a valid key
		validKeys := server.getValidKeys()
		if len(validKeys) == 0 {
			http.Error(w, "No valid keys available", http.StatusInternalServerError)
			return
		}
		keyPair = validKeys[0]
	}

	// Create JWT with standard claims
	token := jwt.NewWithClaims(jwt.SigningMethodRS256, jwt.MapClaims{
		"sub": "user123",
		"iat": time.Now().Unix(),
		"exp": keyPair.ExpiresAt.Unix(),
	})

	// Add kid to header
	token.Header["kid"] = keyPair.Kid

	// Sign the token
	tokenString, err := token.SignedString(keyPair.PrivateKey)
	if err != nil {
		http.Error(w, "Failed to sign token", http.StatusInternalServerError)
		return
	}

	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(TokenResponse{Token: tokenString})
}

func init() {
	server = NewJWKSServer()
}


func main() {
	// Generate a valid key pair (expires in 1 hour)
	if _, err := server.generateRSAKeyPair(1 * time.Hour); err != nil {
		log.Fatalf("Failed to generate initial key pair: %v", err)
	}

	// Generate an expired key pair (already expired)
	if _, err := server.generateRSAKeyPair(-1 * time.Second); err != nil {
		log.Fatalf("Failed to generate expired key pair: %v", err)
	}

	// Register handlers
	http.HandleFunc("/jwks", jwksHandler)
	http.HandleFunc("/auth", authHandler)

	// Start server
	log.Println("JWKS Server starting on port 8080...")
	if err := http.ListenAndServe(":8080", nil); err != nil {
		log.Fatalf("Server failed to start: %v", err)
	}
}

