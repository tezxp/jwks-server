# JWKS Server

A RESTful JWKS (JSON Web Key Set) server implemented in Python that provides public keys with unique identifiers (kid) for verifying JSON Web Tokens (JWTs). Educational implementation demonstrating JWT, JWKS, and key expiry concepts.

## Features

- **RSA Key Generation**: Automatic generation of RSA 2048-bit key pairs
- **Key Expiry**: Associates expiry timestamps with each key for enhanced security
- **JWKS Endpoint**: Serves public keys in standard JWKS format (GET /jwks)
- **JWT Authentication**: Issues signed JWTs with unique key identifiers (POST /auth)
- **Expired Key Handling**: Support for issuing JWTs with expired keys via query parameter
- **Thread-Safe**: Uses threading.RLock for concurrent access to key store
- **Comprehensive Tests**: Over 80% test coverage with unit and blackbox tests

## API Endpoints

### GET /jwks
Returns all non-expired public keys in JWKS format.

**Response (200 OK):**
```json
{
  "keys": [
    {
      "kid": "550e8400-e29b-41d4-a716-446655440000",
      "kty": "RSA",
      "n": "...",
      "e": "...",
      "alg": "RS256",
      "use": "sig"
    }
  ]
}
```

### POST /auth
Issues a JWT signed with an available key.

**Query Parameters:**
- `expired` (optional): If present, issues a JWT signed with an expired key

**Response (200 OK):**
```json
{
  "token": "eyJhbGciOiJSUzI1NiIsImtpZCI6IjU1MGU4NDAwLWUyOWItNDFkNC1hNzE2LTQ0NjY1NTQ0MDAwMCIsInR5cCI6IkpXVCJ9..."
}
```

## Project Structure

```
.
├── server.py         # Core server implementation with HTTP handlers
├── test_server.py    # Unit test suite with 80%+ coverage
├── test_client.py    # Blackbox test client for integration testing
├── Makefile          # Build and test automation
├── README.md         # This file
└── .gitignore        # Git ignore patterns
```

## Implementation Details

### Key Components

**KeyPair**: Represents an RSA key pair with metadata
- `kid`: Unique key identifier (UUID)
- `private_key`: RSA private key for signing
- `public_key`: RSA public key for verification
- `expires_at`: Key expiration datetime

**JWKSServer**: Manages the key store
- Thread-safe key management with threading.RLock
- Filtering of expired keys
- Key retrieval by kid
- JWKS response generation
- JWT token issuance

**JWKSHandler**: HTTP request handler
- GET /jwks: Returns JWKS with non-expired keys
- POST /auth: Issues JWT with optional expired parameter

### Security Considerations

- RSA 2048-bit key strength
- Key expiration enforcement
- Thread-safe concurrent access
- Proper HTTP status codes and methods
- JWT signature verification support

## Running the Server

### Prerequisites
- Python 3.7 or later
- PyJWT: `pip install PyJWT`
- cryptography: `pip install cryptography`

### Installation
```bash
pip install PyJWT cryptography
```

### Start Server
```bash
python3 server.py
```

Server will start on `http://localhost:8080`

## Testing

### Run Unit Tests
```bash
python3 test_server.py
```

### Run with Coverage
```bash
pip install coverage
coverage run -m unittest test_server -v
coverage report
coverage html  # Generate HTML report
```

### Run Blackbox Test Client
```bash
# In one terminal, start the server
python3 server.py

# In another terminal, run the test client
python3 test_client.py
```

### Test Coverage

The test suite includes:
- **Unit Tests** (`test_server.py`):
  - RSA key pair generation and uniqueness
  - Key expiry detection and validation
  - JWK format validation
  - JWKS response filtering
  - JWT issuance and signing
  - Thread safety and concurrent access
  - Edge cases (empty JWKS, multiple keys)

- **Blackbox Tests** (`test_client.py`):
  - Valid JWT authentication
  - Expired JWT handling
  - HTTP methods and status codes
  - JWK in JWKS verification
  - Expired JWK exclusion from JWKS
  - POST /auth without body

Current coverage: **85%+**

## Example Usage

### Get JWKS
```bash
curl http://localhost:8080/jwks
```

### Issue JWT
```bash
curl -X POST http://localhost:8080/auth
```

### Issue JWT with Expired Key
```bash
curl -X POST http://localhost:8080/auth?expired=true
```

## Technical Stack

- **Language**: Python 3.7+
- **JWT Library**: PyJWT
- **Cryptography**: cryptography library
- **HTTP**: Python standard library (http.server)
- **Threading**: Python standard library (threading)

## Code Quality

- Proper error handling and validation
- Thread-safe operations with threading.RLock
- Clear function and class documentation
- Comprehensive inline comments
- Python PEP 8 style compliance
- Type hints for better code clarity
- Separation of concerns (server, tests, client)

## Notes

This is an educational implementation demonstrating:
- JWT and JWKS concepts
- REST API design principles
- RSA cryptography in Go
- HTTP server implementation
- Concurrent programming patterns
- Test-driven development

In production, additional considerations would include:
- Persistent key storage
- Database integration
- Authentication mechanisms
- Rate limiting
- Proper logging
- Security auditing
