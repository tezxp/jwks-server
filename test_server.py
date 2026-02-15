#!/usr/bin/env python3
"""
Unit tests for JWKS Server
Tests key generation, JWKS format, JWT issuance, and expiry handling
"""

import unittest
import time
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, MagicMock

try:
    import jwt
except ImportError:
    print("Error: PyJWT not installed. Install with: pip install PyJWT")
    exit(1)

try:
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives import serialization
except ImportError:
    print("Error: cryptography not installed. Install with: pip install cryptography")
    exit(1)

# Import server module
import sys
sys.path.insert(0, '/Users/tezeshpenikelapati/Desktop/jwks-server')
from server import KeyPair, JWKSServer


class TestKeyPair(unittest.TestCase):
    """Tests for KeyPair class"""
    
    def test_key_pair_generation(self):
        """Test that KeyPair generates valid RSA keys"""
        kp = KeyPair(timedelta(hours=1))
        self.assertIsNotNone(kp.kid)
        self.assertIsNotNone(kp.private_key)
        self.assertIsNotNone(kp.public_key)
        self.assertIsNotNone(kp.expires_at)
    
    def test_key_pair_has_unique_kid(self):
        """Test that each KeyPair has unique kid"""
        kp1 = KeyPair(timedelta(hours=1))
        kp2 = KeyPair(timedelta(hours=1))
        self.assertNotEqual(kp1.kid, kp2.kid)
    
    def test_key_expiry_detection(self):
        """Test is_expired() method"""
        # Future expiry
        kp_valid = KeyPair(timedelta(hours=1))
        self.assertFalse(kp_valid.is_expired())
        
        # Past expiry
        kp_expired = KeyPair(timedelta(seconds=-1))
        time.sleep(0.1)  # Ensure time has passed
        self.assertTrue(kp_expired.is_expired())
    
    def test_jwk_format(self):
        """Test JWK format output"""
        kp = KeyPair(timedelta(hours=1))
        jwk = kp.to_jwk()
        
        # Check required fields
        self.assertEqual(jwk["kty"], "RSA")
        self.assertEqual(jwk["alg"], "RS256")
        self.assertEqual(jwk["use"], "sig")
        self.assertEqual(jwk["kid"], kp.kid)
        self.assertIn("n", jwk)  # modulus
        self.assertIn("e", jwk)  # exponent
        
        # Values should be base64url encoded
        self.assertIsInstance(jwk["n"], str)
        self.assertIsInstance(jwk["e"], str)


class TestJWKSServer(unittest.TestCase):
    """Tests for JWKSServer class"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.server = JWKSServer()
    
    def test_server_initialization(self):
        """Test server initializes empty"""
        self.assertEqual(len(self.server.keys), 0)
    
    def test_generate_key_pair(self):
        """Test key pair generation and storage"""
        kp = self.server.generate_key_pair(timedelta(hours=1))
        self.assertIn(kp.kid, self.server.keys)
        self.assertEqual(self.server.keys[kp.kid], kp)
    
    def test_get_valid_keys(self):
        """Test filtering of valid keys"""
        # Add valid key
        kp_valid = self.server.generate_key_pair(timedelta(hours=1))
        # Add expired key
        kp_expired = self.server.generate_key_pair(timedelta(seconds=-1))
        time.sleep(0.1)
        
        valid_keys = self.server.get_valid_keys()
        
        # Should only have valid key
        self.assertEqual(len(valid_keys), 1)
        self.assertEqual(valid_keys[0].kid, kp_valid.kid)
    
    def test_get_key_by_kid(self):
        """Test key retrieval by kid"""
        kp = self.server.generate_key_pair(timedelta(hours=1))
        retrieved = self.server.get_key_by_kid(kp.kid)
        self.assertEqual(retrieved, kp)
    
    def test_get_nonexistent_key(self):
        """Test retrieval of non-existent key"""
        result = self.server.get_key_by_kid("nonexistent")
        self.assertIsNone(result)
    
    def test_get_jwks_response(self):
        """Test JWKS response format"""
        self.server.generate_key_pair(timedelta(hours=1))
        self.server.generate_key_pair(timedelta(seconds=-1))
        time.sleep(0.1)
        
        jwks = self.server.get_jwks()
        
        self.assertIn("keys", jwks)
        self.assertEqual(len(jwks["keys"]), 1)  # Only valid key
        
        key = jwks["keys"][0]
        self.assertEqual(key["kty"], "RSA")
        self.assertIn("kid", key)
    
    def test_issue_token_with_valid_key(self):
        """Test JWT issuance with valid key"""
        self.server.generate_key_pair(timedelta(hours=1))
        
        token = self.server.issue_token(use_expired=False)
        
        self.assertIsNotNone(token)
        self.assertIsInstance(token, str)
    
    def test_issue_token_with_expired_key(self):
        """Test JWT issuance with expired key"""
        self.server.generate_key_pair(timedelta(seconds=-1))
        time.sleep(0.1)
        
        token = self.server.issue_token(use_expired=True)
        
        self.assertIsNotNone(token)
        self.assertIsInstance(token, str)
    
    def test_issue_token_fails_without_valid_key(self):
        """Test that token issuance fails without valid key"""
        # Only expired keys
        self.server.generate_key_pair(timedelta(seconds=-1))
        time.sleep(0.1)
        
        token = self.server.issue_token(use_expired=False)
        self.assertIsNone(token)
    
    def test_issue_token_fails_without_expired_key(self):
        """Test that expired token fails without expired key"""
        # Only valid keys
        self.server.generate_key_pair(timedelta(hours=1))
        
        token = self.server.issue_token(use_expired=True)
        self.assertIsNone(token)


class TestJWTValidation(unittest.TestCase):
    """Tests for JWT validation"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.server = JWKSServer()
    
    def test_jwt_structure(self):
        """Test that issued JWT has correct structure"""
        self.server.generate_key_pair(timedelta(hours=1))
        token = self.server.issue_token(use_expired=False)
        
        # Should have 3 parts separated by dots
        parts = token.split('.')
        self.assertEqual(len(parts), 3)
    
    def test_jwt_contains_kid_in_header(self):
        """Test that JWT contains kid in header"""
        kp = self.server.generate_key_pair(timedelta(hours=1))
        token = self.server.issue_token(use_expired=False)
        
        # Decode header
        header = jwt.get_unverified_header(token)
        self.assertIn("kid", header)
        self.assertEqual(header["kid"], kp.kid)
    
    def test_jwt_contains_required_claims(self):
        """Test that JWT contains required claims"""
        self.server.generate_key_pair(timedelta(hours=1))
        token = self.server.issue_token(use_expired=False)
        
        # Decode claims
        claims = jwt.decode(token, options={"verify_signature": False})
        
        self.assertIn("sub", claims)
        self.assertIn("iat", claims)
        self.assertIn("exp", claims)
        self.assertEqual(claims["sub"], "user123")
    
    def test_expired_jwt_has_past_expiry(self):
        """Test that expired JWT has exp in past"""
        self.server.generate_key_pair(timedelta(seconds=-10))
        time.sleep(0.2)
        
        token = self.server.issue_token(use_expired=True)
        
        claims = jwt.decode(token, options={"verify_signature": False})
        exp = claims["exp"]
        
        # exp should be in the past
        self.assertLess(exp, time.time())
    
    def test_valid_jwt_has_future_expiry(self):
        """Test that valid JWT has exp in future"""
        self.server.generate_key_pair(timedelta(hours=1))
        
        token = self.server.issue_token(use_expired=False)
        
        claims = jwt.decode(token, options={"verify_signature": False})
        exp = claims["exp"]
        
        # exp should be in the future
        self.assertGreater(exp, time.time())


class TestThreadSafety(unittest.TestCase):
    """Tests for thread safety"""
    
    def test_concurrent_key_generation(self):
        """Test that concurrent key generation is safe"""
        import threading
        
        server = JWKSServer()
        keys_generated = []
        
        def generate_keys():
            for _ in range(10):
                kp = server.generate_key_pair(timedelta(hours=1))
                keys_generated.append(kp.kid)
        
        threads = [threading.Thread(target=generate_keys) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        # All keys should be unique and stored
        self.assertEqual(len(keys_generated), 50)
        self.assertEqual(len(server.keys), 50)
        self.assertEqual(len(set(keys_generated)), 50)  # All unique


class TestEdgeCases(unittest.TestCase):
    """Tests for edge cases"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.server = JWKSServer()
    
    def test_empty_jwks(self):
        """Test JWKS response with no valid keys"""
        self.server.generate_key_pair(timedelta(seconds=-1))
        time.sleep(0.1)
        
        jwks = self.server.get_jwks()
        self.assertEqual(len(jwks["keys"]), 0)
    
    def test_multiple_valid_keys(self):
        """Test JWKS with multiple valid keys"""
        for i in range(5):
            self.server.generate_key_pair(timedelta(hours=1))
        
        jwks = self.server.get_jwks()
        self.assertEqual(len(jwks["keys"]), 5)
        
        # All should have unique kids
        kids = [k["kid"] for k in jwks["keys"]]
        self.assertEqual(len(set(kids)), 5)


if __name__ == "__main__":
    # Run tests with coverage
    unittest.main(verbosity=2)
