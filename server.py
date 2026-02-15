#!/usr/bin/env python3
"""
JWKS Server - A JSON Web Key Set server for JWT verification
Educational implementation of a JWKS server with JWT support
"""

import json
import threading
import time
import uuid
import calendar
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
import base64
import hashlib

try:
    from http.server import HTTPServer, BaseHTTPRequestHandler
    from urllib.parse import parse_qs, urlparse
except ImportError:
    from BaseHTTPServer import HTTPServer, BaseHTTPRequestHandler
    from urlparse import parse_qs, urlparse

try:
    import jwt
except ImportError:
    print("Error: PyJWT not installed. Install with: pip install PyJWT")
    exit(1)

try:
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
except ImportError:
    print("Error: cryptography not installed. Install with: pip install cryptography")
    exit(1)


class KeyPair:
    """Represents an RSA key pair with metadata"""
    
    def __init__(self, expires_in: timedelta):
        """Generate RSA key pair with expiry"""
        self.kid = str(uuid.uuid4())  # Key ID
        self.private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
            backend=default_backend()
        )
        self.public_key = self.private_key.public_key()
        # Use UTC timezone for proper timestamp handling
        self.expires_at = datetime.now(timezone.utc) + expires_in
    
    def is_expired(self) -> bool:
        """Check if key is expired"""
        return datetime.now(timezone.utc) > self.expires_at
    
    def to_jwk(self) -> Dict:
        """Convert public key to JWK format"""
        public_numbers = self.public_key.public_numbers()
        
        # Convert to base64url
        def int_to_base64url(value: int, length: int) -> str:
            """Convert integer to base64url string"""
            bytes_value = value.to_bytes(length, byteorder='big')
            return base64.urlsafe_b64encode(bytes_value).rstrip(b'=').decode('utf-8')
        
        # Calculate byte length needed
        n_bytes = (public_numbers.n.bit_length() + 7) // 8
        e_bytes = (public_numbers.e.bit_length() + 7) // 8
        
        return {
            "kid": self.kid,
            "kty": "RSA",
            "n": int_to_base64url(public_numbers.n, n_bytes),
            "e": int_to_base64url(public_numbers.e, e_bytes),
            "alg": "RS256",
            "use": "sig"
        }


class JWKSServer:
    """Manages JWKS server state"""
    
    def __init__(self):
        """Initialize JWKS server"""
        self.keys: Dict[str, KeyPair] = {}
        self.lock = threading.RLock()
    
    def generate_key_pair(self, expires_in: timedelta) -> KeyPair:
        """Generate and store a new key pair"""
        key_pair = KeyPair(expires_in)
        with self.lock:
            self.keys[key_pair.kid] = key_pair
        return key_pair
    
    def get_valid_keys(self) -> List[KeyPair]:
        """Get all non-expired keys"""
        with self.lock:
            return [kp for kp in self.keys.values() if not kp.is_expired()]
    
    def get_key_by_kid(self, kid: str) -> Optional[KeyPair]:
        """Get key by kid (including expired)"""
        with self.lock:
            return self.keys.get(kid)
    
    def get_jwks(self) -> Dict:
        """Get JWKS response with only valid keys"""
        keys = [kp.to_jwk() for kp in self.get_valid_keys()]
        return {"keys": keys}
    
    def issue_token(self, use_expired: bool = False) -> Optional[str]:
        """Issue a JWT signed with appropriate key"""
        if use_expired:
            # Find an expired key
            with self.lock:
                for kp in self.keys.values():
                    if kp.is_expired():
                        key_pair = kp
                        break
                else:
                    return None
        else:
            # Find a valid key
            valid_keys = self.get_valid_keys()
            if not valid_keys:
                return None
            key_pair = valid_keys[0]
        
        # Create JWT
        now = datetime.now(timezone.utc)
        claims = {
            "sub": "user123",
            "iat": int(now.timestamp()),
            "exp": int(key_pair.expires_at.timestamp())
        }
        
        # Sign token
        private_pem = key_pair.private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        )
        
        token = jwt.encode(
            claims,
            private_pem,
            algorithm="RS256",
            headers={"kid": key_pair.kid}
        )
        
        return token


# Global server instance
jwks_server = JWKSServer()


class JWKSHandler(BaseHTTPRequestHandler):
    """HTTP request handler for JWKS endpoints"""
    
    def do_GET(self):
        """Handle GET requests"""
        path = urlparse(self.path).path
        
        if path == "/jwks":
            self.handle_jwks()
        elif path == "/auth":
            # /auth only allows POST
            self.send_error(405, "Method Not Allowed")
        else:
            self.send_error(404)
    
    def do_POST(self):
        """Handle POST requests"""
        path = urlparse(self.path).path
        
        if path == "/auth":
            self.handle_auth()
        elif path == "/jwks":
            # /jwks only allows GET
            self.send_error(405, "Method Not Allowed")
        else:
            self.send_error(404)
    
    def handle_jwks(self):
        """GET /jwks - Return JWKS"""
        response = jwks_server.get_jwks()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(response).encode('utf-8'))
    
    def handle_auth(self):
        """POST /auth - Issue JWT"""
        # Check for expired parameter
        query = parse_qs(urlparse(self.path).query)
        use_expired = "expired" in query
        
        token = jwks_server.issue_token(use_expired=use_expired)
        
        if not token:
            self.send_error(500, "Failed to issue token")
            return
        
        response = {"token": token}
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(response).encode('utf-8'))
    
    def log_message(self, format, *args):
        """Suppress default logging"""
        return


def run_server(port: int = 8080):
    """Run the JWKS server"""
    # Initialize server with one valid and one expired key
    jwks_server.generate_key_pair(timedelta(hours=1))
    jwks_server.generate_key_pair(timedelta(seconds=-1))
    
    server_address = ("", port)
    httpd = HTTPServer(server_address, JWKSHandler)
    
    print(f"JWKS Server starting on port {port}...")
    print(f"GET  /jwks -> Returns non-expired public keys")
    print(f"POST /auth -> Issues JWT")
    print(f"POST /auth?expired=true -> Issues JWT with expired key")
    
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        httpd.shutdown()


if __name__ == "__main__":
    run_server()
