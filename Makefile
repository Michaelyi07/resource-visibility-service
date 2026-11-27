.PHONY: setup test test-pg clean

setup:
	pip install -r requirements.txt

test:
	pytest -v

# Runs the suite against PostgreSQL 16 (DATABASE_URL must point at it):
#   export DATABASE_URL=postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/visibility_db
test-pg:
	pytest -v

clean:
	rm -rf .pytest_cache __pycache__ resource_visibility/__pycache__ tests/__pycache__ *.sqlite3
