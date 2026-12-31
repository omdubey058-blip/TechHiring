"""Run the optional private development preview using the bundled local database."""

import os
import runpy
import sys

from dotenv import load_dotenv

load_dotenv()
if os.getenv("ENVIRONMENT") != "development" or ".pg" not in os.getenv("DATABASE_URL", ""):
    raise SystemExit("Use manage.py runserver with your own database.")
runpy.run_path("localdb.py")
os.execv(sys.executable, [sys.executable, "manage.py", "runserver", "0.0.0.0:3000", "--noreload"])
