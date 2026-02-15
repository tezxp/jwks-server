.PHONY: help install run test coverage test-client clean docs lint format

# Install dependencies
install:
	@echo "Installing dependencies..."
	@pip install PyJWT cryptography requests coverage

# Run the server
run:
	@echo "Starting JWKS server on port 8080..."
	@python3 server.py

# Run unit tests
test:
	@echo "Running unit tests..."
	@python3 test_server.py

# Generate coverage report
coverage:
	@echo "Generating coverage report..."
	@coverage run -m unittest test_server -v
	@coverage report -m
	@echo ""
	@echo "Generating HTML coverage report..."
	@coverage html
	@echo "Coverage report: htmlcov/index.html"

# Run the Python blackbox test client
test-client:
	@echo "Running blackbox test client..."
	@python3 test_client.py

# Run all tests
test-all: test coverage test-client

# Lint code
lint:
	@echo "Checking code style..."
	@python3 -m pylint server.py test_server.py test_client.py || echo "Install pylint for full linting: pip install pylint"
	@echo "Checking with flake8..."
	@python3 -m flake8 server.py test_server.py test_client.py || echo "Install flake8 for checking: pip install flake8"

# Format code
format:
	@echo "Formatting code with black..."
	@python3 -m black server.py test_server.py test_client.py || echo "Install black for formatting: pip install black"

# Clean up
clean:
	@echo "Cleaning up..."
	@rm -rf __pycache__ *.pyc .coverage htmlcov/ .pytest_cache/
	@find . -type d -name __pycache__ -delete

# View documentation
docs:
	@echo "Opening README..."
	@open README.md || cat README.md

# Default target
.DEFAULT_GOAL := help

help:
	@echo "JWKS Server Python - Makefile"
	@echo ""
	@echo "Available targets:"
	@echo "  make install       - Install Python dependencies"
	@echo "  make run           - Start the JWKS server on port 8080"
	@echo "  make test          - Run unit tests"
	@echo "  make coverage      - Generate coverage report (text + HTML)"
	@echo "  make test-client   - Run blackbox test client"
	@echo "  make test-all      - Run all tests (unit + coverage + client)"
	@echo "  make lint          - Lint code with pylint and flake8"
	@echo "  make format        - Format code with black"
	@echo "  make clean         - Clean up artifacts and cache"
	@echo "  make docs          - View documentation"
	@echo "  make help          - Show this help message"
	@echo ""
	@echo "Quick start:"
	@echo "  1. make install    # Install dependencies"
	@echo "  2. make run        # Start server in one terminal"
	@echo "  3. make test-all   # Run all tests in another terminal"

