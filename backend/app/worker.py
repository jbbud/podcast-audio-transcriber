from redis import Redis
from rq import Queue, Worker

from app.config import get_settings


def main() -> None:
    settings = get_settings()
    redis_connection = Redis.from_url(settings.redis_url)
    queue = Queue(settings.job_queue_name, connection=redis_connection)
    worker = Worker([queue], connection=redis_connection)
    worker.work()


if __name__ == "__main__":
    main()
