"""Import the official BMF list into the configured application database immediately."""

import asyncio

from bmf_refresh import refresh_dataset
from database import engine


if __name__ == "__main__":
    if not asyncio.run(refresh_dataset(engine)):
        raise SystemExit("BMF import failed. The previous dataset, if present, is still available.")
    print("Validated BMF dataset imported successfully.")
