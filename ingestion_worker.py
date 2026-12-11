
import json
import logging

from confluent_kafka import Consumer

from database import SessionLocal
from models import Document
from rag import ingest_document
from redis_service import invalidate_workspace_cache

from kafka_service import (
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_INGESTION_TOPIC,
    KAFKA_CONSUMER_GROUP
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


# ---------- Process Document ----------

def process_document(event):

    document_id = int(event["document_id"])
    workspace_id = int(event["workspace_id"])

    db = SessionLocal()

    try:
        document = db.get(Document, document_id)

        if document is None:
            logger.warning(
                "Document %s no longer exists",
                document_id
            )
            return

        if document.workspace_id != workspace_id:
            logger.warning("Workspace mismatch")
            return

        # Avoid processing completed documents again

        if document.status == "ready":
            logger.info(
                "Document %s already processed",
                document_id
            )
            return

        document.status = "processing"
        db.commit()

        logger.info(
            "Processing document %s: %s",
            document.id,
            document.filename
        )

        try:
            chunk_count = ingest_document(
                document_id=document.id,
                workspace_id=document.workspace_id,
                filename=document.filename,
                file_path=document.file_path
            )

            if chunk_count == 0:
                raise ValueError("No text chunks extracted")

        except Exception:
            db.rollback()

            document = db.get(Document, document_id)

            if document is not None:
                document.status = "failed"
                db.commit()

            logger.exception(
                "Document %s ingestion failed",
                document_id
            )
            return

        document.status = "ready"
        db.commit()

        invalidate_workspace_cache(workspace_id)

        logger.info(
            "Document %s READY | Chunks created: %s",
            document_id,
            chunk_count
        )

    finally:
        db.close()


# ---------- Kafka Consumer ----------

def run_worker():

    consumer = Consumer({
    "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
    "group.id": KAFKA_CONSUMER_GROUP,
    "auto.offset.reset": "earliest",
    "enable.auto.commit": False,
    "max.poll.interval.ms": 900000,
    "broker.address.family": "v4"
})

    consumer.subscribe([KAFKA_INGESTION_TOPIC])

    logger.info("Kafka ingestion worker started")
    logger.info(
        "Listening to topic: %s",
        KAFKA_INGESTION_TOPIC
    )

    try:
        while True:

            message = consumer.poll(1.0)

            if message is None:
                continue

            if message.error():
                logger.error(message.error())
                continue

            try:
                event = json.loads(
                    message.value().decode("utf-8")
                )

                if event["event_type"] != (
                    "document.ingestion.requested"
                ):
                    consumer.commit(
                        message=message,
                        asynchronous=False
                    )
                    continue

                int(event["document_id"])
                int(event["workspace_id"])

            except (ValueError, KeyError, TypeError):
                logger.exception("Invalid Kafka event")

                consumer.commit(
                    message=message,
                    asynchronous=False
                )
                continue

            logger.info(
                "Event received | Partition: %s | Offset: %s",
                message.partition(),
                message.offset()
            )

            process_document(event)

            consumer.commit(
                message=message,
                asynchronous=False
            )

            logger.info("Kafka offset committed")

    except KeyboardInterrupt:
        logger.info("Worker shutting down")

    finally:
        consumer.close()


if __name__ == "__main__":
    run_worker()
