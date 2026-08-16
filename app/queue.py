from arq import ArqRedis, create_pool
from arq.connections import RedisSettings

from app.config import get_settings


async def create_redis_pool() -> ArqRedis:
    return await create_pool(RedisSettings.from_dsn(get_settings().redis_url))


async def enqueue_turn(redis: ArqRedis, negotiation_id: str, participant_id: str) -> str | None:
    job = await redis.enqueue_job(
        "run_agent_turn",
        negotiation_id,
        participant_id,
    )
    return job.job_id if job else None
