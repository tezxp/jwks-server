#!/bin/bash
# Run server and tests script
set -e

echo "Starting JWKS Server..."
python3 /Users/tezeshpenikelapati/Desktop/jwks-server/server.py &
SERVER_PID=$!

# Wait for server to start
sleep 3

echo ""
echo "Running blackbox tests..."
python3 /Users/tezeshpenikelapati/Desktop/jwks-server/test_client.py

# Kill server
kill $SERVER_PID 2>/dev/null || true
