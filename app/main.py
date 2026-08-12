"""SteadyFocusCo Backlink Engine - main entry point.

Run the dashboard:
    uvicorn app.main:app --host 127.0.0.1 --port 8000

Run a scheduled job:
    python -m app.main run daily_discovery
"""
import argparse
import logging
import sys
from pathlib import Path

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI

from app.config import ConfigError, settings
from app.dashboard.routes import router as dashboard_router
from app.scheduler.jobs import JOBS, run_job

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.log_level, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def validate_config() -> None:
    """Validate configuration at startup."""
    try:
        settings.validate()
    except ConfigError as e:
        logger.error("Configuration error: %s", e)
        raise


# Validate config at import time
validate_config()

# Create FastAPI app
app = FastAPI(
    title="SteadyFocusCo Backlink Engine",
    description="Automated backlink prospecting and monitoring for SteadyFocusCo",
    version="1.0.0",
)

# Include dashboard routes
app.include_router(dashboard_router)


@app.get("/")
def root():
    """Root endpoint - redirects to dashboard."""
    from fastapi.responses import RedirectResponse

    return RedirectResponse(url="/api/")


def main() -> None:
    """CLI entry point for running scheduled jobs."""
    parser = argparse.ArgumentParser(description="SteadyFocusCo Backlink Engine")
    subparsers = parser.add_subparsers(dest="command")

    run_parser = subparsers.add_parser("run", help="Run a scheduled job")
    run_parser.add_argument("job", choices=list(JOBS.keys()), help="Job name")

    list_parser = subparsers.add_parser("list-jobs", help="List available jobs")

    args = parser.parse_args()

    if args.command == "list-jobs":
        print("Available jobs:")
        for name in JOBS:
            print(f"  {name}")
        return

    if args.command == "run":
        logger.info("Running job: %s", args.job)
        result = run_job(args.job)
        logger.info("Job %s result: %s", args.job, result)
        return

    parser.print_help()


if __name__ == "__main__":
    main()