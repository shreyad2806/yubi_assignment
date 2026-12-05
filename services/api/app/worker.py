"""Command-line runner for the PostgreSQL evaluation queue."""

from __future__ import annotations

import argparse
import asyncio
import math
import os
import socket
import time
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import create_db_engine, create_session_factory
from app.repositories.evaluation_job import (
    EvaluationJobRepository,
    StaleEvaluationJobClaimError,
)
from app.services.evaluation import EvaluationService

logger = get_logger(__name__)


class EvaluationWorker:
    """Runs queue claims using independent transactions for claim and completion."""

    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        *,
        worker_id: str,
        settings: Settings,
        workspace_id: UUID | None = None,
    ) -> None:
        self._sessions = sessions
        self._worker_id = worker_id
        self._settings = settings
        self._workspace_id = workspace_id

    async def process_one(self) -> bool:
        """Process at most one due job; return whether a job was claimed."""
        async with self._sessions() as session:
            async with session.begin():
                claim = await EvaluationJobRepository.claim_one(
                    session,
                    worker_id=self._worker_id,
                    workspace_id=self._workspace_id,
                    lease_seconds=self._settings.WORKER_LEASE_SECONDS,
                    retry_base_seconds=self._settings.WORKER_RETRY_BASE_SECONDS,
                    retry_max_seconds=self._settings.WORKER_RETRY_MAX_SECONDS,
                )
        if claim is None:
            return False

        try:
            started_at = datetime.now(UTC)
            started_clock = time.perf_counter()
            async with self._sessions() as session:
                async with session.begin():
                    inputs = await EvaluationService.load_input(session, claim=claim)

            result = EvaluationService.evaluate(inputs)
            async with self._sessions() as session:
                async with session.begin():
                    await EvaluationJobRepository.renew_lease(
                        session,
                        claim=claim,
                        lease_seconds=self._settings.WORKER_LEASE_SECONDS,
                    )

            async with self._sessions() as session:
                async with session.begin():
                    run = await EvaluationService.persist(
                        session,
                        claim=claim,
                        inputs=inputs,
                        result=result,
                        started_at=started_at,
                        duration_ms=int((time.perf_counter() - started_clock) * 1000),
                        lease_seconds=self._settings.WORKER_LEASE_SECONDS,
                    )
            logger.info(
                "evaluation_job_processed",
                workspace_id=str(claim.workspace_id),
                call_id=str(claim.call_id),
                job_id=str(claim.job_id),
                evaluation_run_id=str(run.id),
                outcome=result.overall_outcome,
            )
        except StaleEvaluationJobClaimError:
            logger.warning(
                "evaluation_job_claim_lost",
                workspace_id=str(claim.workspace_id),
                call_id=str(claim.call_id),
                job_id=str(claim.job_id),
                worker_id=self._worker_id,
            )
            return True
        except Exception as exc:
            try:
                async with self._sessions() as session:
                    async with session.begin():
                        status = await EvaluationJobRepository.record_failure(
                            session,
                            claim=claim,
                            error=exc,
                            lease_seconds=self._settings.WORKER_LEASE_SECONDS,
                            retry_base_seconds=self._settings.WORKER_RETRY_BASE_SECONDS,
                            retry_max_seconds=self._settings.WORKER_RETRY_MAX_SECONDS,
                        )
            except StaleEvaluationJobClaimError:
                logger.warning(
                    "evaluation_job_failure_claim_lost",
                    workspace_id=str(claim.workspace_id),
                    call_id=str(claim.call_id),
                    job_id=str(claim.job_id),
                    worker_id=self._worker_id,
                )
                return True
            logger.error(
                "evaluation_job_processing_failed",
                workspace_id=str(claim.workspace_id),
                call_id=str(claim.call_id),
                job_id=str(claim.job_id),
                status=status,
                error=str(exc),
                exc_info=True,
            )
        return True

    async def drain(self) -> int:
        """Process due jobs until the queue has no immediately claimable job."""
        processed = 0
        while await self.process_one():
            processed += 1
        return processed

    async def run_continuously(self, *, poll_interval: float) -> None:
        """Poll indefinitely, sleeping only while the queue is empty."""
        while True:
            claimed = await self.process_one()
            if not claimed:
                await asyncio.sleep(poll_interval)


async def _run_cli(
    *,
    mode: str,
    worker_id: str,
    poll_interval: float,
    settings: Settings,
) -> None:
    engine = create_db_engine(settings)
    sessions = create_session_factory(engine)
    worker = EvaluationWorker(sessions, worker_id=worker_id, settings=settings)
    try:
        if mode == "once":
            await worker.process_one()
        elif mode == "drain":
            count = await worker.drain()
            logger.info("evaluation_queue_drained", processed=count)
        else:
            await worker.run_continuously(poll_interval=poll_interval)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="VoiceGuard evaluation worker")
    parser.add_argument(
        "--mode",
        choices=("once", "drain", "continuous"),
        default="once",
        help="Process one job, drain due jobs, or poll continuously.",
    )
    parser.add_argument(
        "--worker-id",
        default=f"{socket.gethostname()[:150]}:{os.getpid()}:{uuid4().hex}",
        help="Unique worker identifier for audit metadata.",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=1.0,
        help="Seconds to wait between empty queue polls in continuous mode.",
    )
    args = parser.parse_args(argv)
    if not math.isfinite(args.poll_interval) or args.poll_interval <= 0:
        parser.error("--poll-interval must be a finite value greater than zero.")

    settings = get_settings()
    configure_logging(settings.LOG_LEVEL, settings.effective_log_format)
    try:
        asyncio.run(
            _run_cli(
                mode=args.mode,
                worker_id=args.worker_id,
                poll_interval=args.poll_interval,
                settings=settings,
            )
        )
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
