import asyncio
import csv
import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool

import bmf
from models import BmfDataset

logger = logging.getLogger(__name__)
RETRY_DELAY = timedelta(hours=1)


def last_import_at(engine: Engine) -> datetime | None:
    with Session(engine) as session:
        imported_at = session.exec(
            select(BmfDataset.imported_at).where(BmfDataset.id == bmf.BMF_DATASET_ID)
        ).one_or_none()
    return bmf.bmf_utc(imported_at) if imported_at is not None else None


def save_dataset(engine: Engine, records: list[bmf.BmfRecord], imported_at: datetime) -> None:
    # Replacing one row atomically keeps records and their timestamp consistent.
    # A slower worker cannot overwrite an import with a newer timestamp.
    insert = sqlite_insert if engine.dialect.name == "sqlite" else postgres_insert
    statement = insert(BmfDataset).values(
        id=bmf.BMF_DATASET_ID, imported_at=imported_at,
        records=bmf.BMF_RECORDS.dump_python(records, mode="json"),
    )
    statement = statement.on_conflict_do_update(
        index_elements=[BmfDataset.id],
        set_={"records": statement.excluded.records, "imported_at": statement.excluded.imported_at},
        where=BmfDataset.imported_at < statement.excluded.imported_at,
    )
    with Session(engine) as session:
        session.execute(statement)
        session.commit()


async def refresh_dataset(engine: Engine) -> bool:
    try:
        content = await asyncio.wait_for(bmf.fetch_bmf_csv(), timeout=30)
        records = bmf.parse_bmf_csv(content)
        imported_at = datetime.now(timezone.utc)
        await run_in_threadpool(save_dataset, engine, records, imported_at)
    except (httpx.HTTPError, TimeoutError, csv.Error, ValueError, ImportError, SQLAlchemyError) as exc:
        logger.warning("BMF import failed (%s); the last usable copy was preserved.", type(exc).__name__)
        return False
    logger.info("BMF import completed at %s (%d records).", imported_at.isoformat(), len(records))
    return True


async def refresh_delay(engine: Engine) -> float:
    try:
        last_success = await run_in_threadpool(last_import_at, engine)
    except SQLAlchemyError as exc:
        logger.warning("Could not check the BMF import schedule (%s).", type(exc).__name__)
        return RETRY_DELAY.total_seconds()

    if last_success is not None:
        remaining = (last_success + bmf.BMF_FRESHNESS - datetime.now(timezone.utc)).total_seconds()
        if remaining > 0:
            return remaining

    return (bmf.BMF_FRESHNESS if await refresh_dataset(engine) else RETRY_DELAY).total_seconds()


async def run_bmf_refresh(engine: Engine) -> None:
    while True:
        await asyncio.sleep(await refresh_delay(engine))
