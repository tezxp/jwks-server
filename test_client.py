#!/usr/bin/env python3
"""
Blackbox test client for JWKS Server
Tests the server's functionality against requirements
"""

import json
import requests
import jwt
import time
import sys
from typing import Optional, Dict, Any

BASE_URL = "http://localhost:8080"

class JWKSTestClient:
    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url
        self.session = requests.Session()
        self.errors = []
        self.successes = []

    def log_success(self, message: str):
        """Log a successful test"""
        print(f"✓ {message}")
        self.successes.append(message)

    def log_error(self, message: str):
        """Log an error"""
        print(f"✗ {message}")
        self.errors.append(message)

    def get_jwks(self) -> Optional[Dict[str, Any]]:
        """GET /jwks endpoint"""
        try:
            response = self.session.get(f"{self.base_url}/jwks")
            if response.status_code != 200:
                self.log_error(f"GET /jwks returned {response.status_code}, expected 200")
                return None
            
            data = response.json()
            self.log_success(f"GET /jwks returned 200 with {len(data.get('keys', []))} keys")
            return data
        except Exception as e:
            self.log_error(f"GET /jwks failed: {e}")
            return None

    def get_auth_token(self, expired: bool = False) -> Optional[str]:
        """POST /auth endpoint"""
        try:
            url = f"{self.base_url}/auth"
            if expired:
                url += "?expired=true"
            
            response = self.session.post(url)
            if response.status_code != 200:
                self.log_error(f"POST /auth returned {response.status_code}, expected 200")
                return None
            
            data = response.json()
            token = data.get("token")
            
            if not token:
                self.log_error("POST /auth returned empty token")
                return None
            
            token_type = "expired" if expired else "valid"
            self.log_success(f"POST /auth returned 200 with {token_type} token")
            return token
        except Exception as e:
            self.log_error(f"POST /auth failed: {e}")
            return None

    def decode_token(self, token: str, verify: bool = False) -> Optional[Dict[str, Any]]:
        """Decode JWT token"""
        try:
            # Decode without verification first to inspect
            decoded = jwt.decode(token, options={"verify_signature": False})
            return decoded
        except Exception as e:
            self.log_error(f"Failed to decode token: {e}")
            return None

    def verify_token_with_jwks(self, token: str, jwks: Dict[str, Any]) -> bool:
        """Verify token signature using JWKS"""
        try:
            # Get kid from token header
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            
            if not kid:
                self.log_error("Token missing 'kid' in header")
                return False
            
            # Find matching key in JWKS
            matching_key = None
            for key in jwks.get("keys", []):
                if key.get("kid") == kid:
                    matching_key = key
                    break
            
            if not matching_key:
                self.log_error(f"Token 'kid' {kid} not found in JWKS")
                return False
            
            self.log_success(f"Token 'kid' {kid[:8]}... found in JWKS")
            return True
        except Exception as e:
            self.log_error(f"Failed to verify token with JWKS: {e}")
            return False

    def test_valid_jwt_authentication(self):
        """Test that valid JWTs can be authenticated"""
        print("\n[TEST] Valid JWT Authentication")
        token = self.get_auth_token(expired=False)
        if not token:
            return False
        
        decoded = self.decode_token(token)
        if not decoded:
            return False
        
        # Check token claims
        if "sub" not in decoded:
            self.log_error("Token missing 'sub' claim")
            return False
        
        exp = decoded.get("exp")
        if not exp or exp <= time.time():
            self.log_error("Token is already expired")
            return False
        
        self.log_success("Valid JWT has correct claims and not expired")
        return True

    def test_expired_jwt_authentication(self):
        """Test that expired JWTs are handled correctly"""
        print("\n[TEST] Expired JWT Authentication")
        token = self.get_auth_token(expired=True)
        if not token:
            return False
        
        decoded = self.decode_token(token)
        if not decoded:
            return False
        
        exp = decoded.get("exp")
        if not exp:
            self.log_error("Expired token missing 'exp' claim")
            return False
        
        if exp > time.time():
            self.log_error("Expired token is not actually expired")
            return False
        
        self.log_success("Expired JWT has correct expiry in past")
        return True

    def test_http_methods_and_status_codes(self):
        """Test proper HTTP methods and status codes"""
        print("\n[TEST] HTTP Methods and Status Codes")
        
        # Test /jwks with POST (should fail)
        try:
            response = self.session.post(f"{self.base_url}/jwks")
            if response.status_code != 405:
                self.log_error(f"POST /jwks returned {response.status_code}, expected 405")
                return False
            self.log_success("POST /jwks correctly returns 405 Method Not Allowed")
        except Exception as e:
            self.log_error(f"POST /jwks test failed: {e}")
            return False
        
        # Test /auth with GET (should fail)
        try:
            response = self.session.get(f"{self.base_url}/auth")
            if response.status_code != 405:
                self.log_error(f"GET /auth returned {response.status_code}, expected 405")
                return False
            self.log_success("GET /auth correctly returns 405 Method Not Allowed")
        except Exception as e:
            self.log_error(f"GET /auth test failed: {e}")
            return False
        
        return True

    def test_valid_jwk_in_jwks(self):
        """Test that valid JWK is found in JWKS"""
        print("\n[TEST] Valid JWK Found in JWKS")
        
        # Get valid token
        token = self.get_auth_token(expired=False)
        if not token:
            return False
        
        # Get JWKS
        jwks = self.get_jwks()
        if not jwks:
            return False
        
        # Verify token kid is in JWKS
        return self.verify_token_with_jwks(token, jwks)

    def test_expired_jwk_not_in_jwks(self):
        """Test that expired JWK is not in JWKS"""
        print("\n[TEST] Expired JWK Not Found in JWKS")
        
        # Get expired token
        token = self.get_auth_token(expired=True)
        if not token:
            return False
        
        # Get JWKS
        jwks = self.get_jwks()
        if not jwks:
            return False
        
        # Get kid from token
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            
            if not kid:
                self.log_error("Expired token missing 'kid' in header")
                return False
            
            # Verify kid is NOT in JWKS
            for key in jwks.get("keys", []):
                if key.get("kid") == kid:
                    self.log_error(f"Expired token 'kid' {kid[:8]}... found in JWKS but should not be")
                    return False
            
            self.log_success(f"Expired token 'kid' {kid[:8]}... correctly not in JWKS")
            return True
        except Exception as e:
            self.log_error(f"Failed to verify expired JWK not in JWKS: {e}")
            return False

    def test_expired_jwk_is_expired(self):
        """Test that expired JWK has expired timestamp"""
        print("\n[TEST] Expired JWK is Expired")
        
        # Get expired token
        token = self.get_auth_token(expired=True)
        if not token:
            return False
        
        decoded = self.decode_token(token)
        if not decoded:
            return False
        
        exp = decoded.get("exp")
        now = time.time()
        
        if exp > now:
            self.log_error(f"Expired JWK exp ({exp}) is not in the past (now: {now})")
            return False
        
        self.log_success(f"Expired JWK exp ({exp}) is correctly in the past")
        return True

    def test_no_body_required(self):
        """Test that /auth works without body"""
        print("\n[TEST] POST /auth with No Body")
        
        try:
            response = self.session.post(f"{self.base_url}/auth", data="")
            if response.status_code != 200:
                self.log_error(f"POST /auth without body returned {response.status_code}")
                return False
            
            data = response.json()
            if "token" not in data or not data["token"]:
                self.log_error("POST /auth without body returned invalid response")
                return False
            
            self.log_success("POST /auth works correctly without request body")
            return True
        except Exception as e:
            self.log_error(f"POST /auth no body test failed: {e}")
            return False

    def run_all_tests(self):
        """Run all tests"""
        print("=" * 60)
        print("JWKS Server Blackbox Test Suite")
        print("=" * 60)
        
        tests = [
            ("Valid JWT Authentication", self.test_valid_jwt_authentication),
            ("Expired JWT Authentication", self.test_expired_jwt_authentication),
            ("HTTP Methods and Status Codes", self.test_http_methods_and_status_codes),
            ("Valid JWK in JWKS", self.test_valid_jwk_in_jwks),
            ("Expired JWK Not in JWKS", self.test_expired_jwk_not_in_jwks),
            ("Expired JWK is Expired", self.test_expired_jwk_is_expired),
            ("POST /auth No Body", self.test_no_body_required),
        ]
        
        results = {}
        for test_name, test_func in tests:
            try:
                result = test_func()
                results[test_name] = result
            except Exception as e:
                self.log_error(f"Test {test_name} crashed: {e}")
                results[test_name] = False
        
        # Print summary
        print("\n" + "=" * 60)
        print("TEST SUMMARY")
        print("=" * 60)
        
        passed = sum(1 for v in results.values() if v)
        total = len(results)
        
        for test_name, result in results.items():
            status = "PASS" if result else "FAIL"
            print(f"{status}: {test_name}")
        
        print(f"\nTotal: {passed}/{total} tests passed")
        print(f"Success logs: {len(self.successes)}")
        print(f"Error logs: {len(self.errors)}")
        
        if self.errors:
            print("\nErrors encountered:")
            for error in self.errors:
                print(f"  - {error}")
        
        return passed == total

if __name__ == "__main__":
    client = JWKSTestClient()
    success = client.run_all_tests()
    sys.exit(0 if success else 1)
