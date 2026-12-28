"""Consume Discover collection jobs. SQS retries messages left unacknowledged."""
import argparse
import json
from .telemetry import Telemetry, operation
from functools import lru_cache
import logging
import os
import signal
from functools import partial
from threading import Event, Thread

from . import access, migrate, reddit_collect, scoring
from .__main__ import SOURCES, check_tokens, collection_sources, make_fit_check
from .feed import Store
from .work_queue import WorkQueue


LOG = logging.getLogger(__name__)


def collect(path, options, account, product):
    if access.payments_on(os.environ) and not access.Access(path, None, os.environ).allows(account):
        return
    store = Store(path, account=account)
    current = store.current()
    if current is not None and current != product:
        return  # The account has moved on to a different product.
    if product in store.products():
        store.refresh(product, retry_errors=True, **options)


def start_reddit(names, path, refresh, stop, scheduler=reddit_collect.Scheduler, thread=Thread):
    """Run the Reddit collector beside the queue when reddit is a collection source (#230).

    Each product whose stored posts changed is refreshed at once; a failed refresh is logged
    and the next queue job or collection cycle tries again. Returns the thread or None.
    """
    if "reddit" not in names:
        return None

    def refresh_one(account, product):
        try:
            refresh(account, product)
        except Exception as error:  # noqa: BLE001 - a failed refresh must not stop collection
            LOG.warning("Reddit feed refresh failed (%s)", type(error).__name__)
    worker = thread(target=scheduler(path, on_update=refresh_one).run, args=(stop,), daemon=True)
    worker.start()
    return worker


@lru_cache(maxsize=1)
def worker_exporter():
    return Telemetry().exporter


def consume_one(queue, refresh):
    message = queue.receive()
    if message is None:
        return
    receipt = message["ReceiptHandle"]
    finished = Event()

    def extend_visibility():
        while not finished.wait(120):
            try:
                queue.extend(receipt)
            except Exception as error:
                LOG.warning("Could not extend collection visibility (%s)", type(error).__name__)

    heartbeat = Thread(target=extend_visibility, daemon=True)
    heartbeat.start()
    try:
        job = json.loads(message["Body"])
        if job["version"] != 1 or not isinstance(job["product"], str):
            raise ValueError("Invalid collection message")
        header = message.get("MessageAttributes", {}).get("traceparent", {}).get("StringValue")
        with operation("SQS process", 5, incoming={"traceparent": header}, exporter=worker_exporter()):
            refresh(job["account"], job["product"])
    except Exception as error:
        LOG.warning("Collection job %s failed (%s)", message.get("MessageId"), type(error).__name__)
        return
    finally:
        finished.set()
        heartbeat.join()
    queue.delete(receipt)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fit-check", action="store_true", help="check requests against confirmed product facts")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    path = os.environ["EB_DATABASE_URL"]
    migrate.require_current(path)
    queue = WorkQueue.connect(os.environ["QUEUE_URL"])
    names = os.environ["EB_COLLECTION_SOURCES"].split(",")
    unknown = [name for name in names if name not in SOURCES]
    if unknown:
        raise SystemExit("Unknown collection sources: " + ",".join(unknown))
    try:
        check_tokens(names, os.environ, path)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    # Threads and X share one daily budget and phrase queue with every other collector.
    provider = scoring.provider_from_env(os.environ)
    options = {"sources": collection_sources(names, path, os.environ),
               "scorer": scoring.scorer(provider),
               "fit_check": make_fit_check(args.fit_check, provider, os.environ)}
    stop = Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    refresh = partial(collect, path, options)
    start_reddit(names, path, refresh, stop)
    while not stop.is_set():
        try:
            consume_one(queue, refresh)
        except Exception as error:
            LOG.warning("SQS receive or delete failed (%s)", type(error).__name__)
            stop.wait(5)


if __name__ == "__main__":
    main()
