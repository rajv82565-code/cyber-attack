import os
import tempfile

# Configure an isolated test environment before the app is imported.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://sm:sm@localhost:5433/sentinelmesh_test")
os.environ["APP_ENV"] = "test"
os.environ["PRIVATE_UPLOAD_DIR"] = tempfile.mkdtemp(prefix="sm-uploads-")
os.environ["SEED_DEMO_USERS"] = "true"
os.environ["SESSION_SECRET"] = "test-secret-not-for-production-000000"
os.environ["MODEL_ENABLED"] = "false"
os.environ["JOB_LEASE_SECONDS"] = "30"
os.environ["WATCH_ROOT"] = tempfile.mkdtemp(prefix="sm-inbox-")
os.environ["CONNECTOR_SETTLE_SECONDS"] = "0"
