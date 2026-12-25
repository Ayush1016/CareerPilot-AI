"""
AWS Lambda ASGI handler for CareerPilot AI FastAPI backend.

Runs `init_db()` on cold start because Mangum uses `lifespan="off"` for serverless execution.
Note: Background asyncio scheduler loops do not persist across Lambda invocations;
use the EventBridge Scheduler rule in `template.yaml` when enabling scheduled ingestion.
"""

from mangum import Mangum
from app.db.database import init_db
from app.main import app

init_db()

handler = Mangum(app, lifespan="off")
