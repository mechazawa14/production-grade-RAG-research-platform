
import os
import json
import uuid
import logging

from datetime import datetime, timezone

from dotenv import load_dotenv
from confluent_kafka import Producer
from confluent_kafka.admin import AdminClient


load_dotenv()

logger = logging.getLogger(__name__)


KAFKA_BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "127.0.0.1:9092"
)

KAFKA_INGESTION_TOPIC = os.getenv(
    "KAFKA_INGESTION_TOPIC",
    "document-ingestion"
)

KAFKA_CONSUMER_GROUP = os.getenv(
    "KAFKA_CONSUMER_GROUP",
    "rag-ingestion-workers"
)


class KafkaPublishError(Exception):
    pass


# ---------- Kafka Health Check ----------

def kafka_health_check():

    try:
        admin = AdminClient({
            "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS
        })

        metadata = admin.list_topics(timeout=5)

        topic = metadata.topics.get(
            KAFKA_INGESTION_TOPIC
        )

        return (
            topic is not None
            and topic.error is None
            and len(topic.partitions) > 0
            and all(
                p.leader >= 0 and p.error is None
                for p in topic.partitions.values()
            )
        )

    except Exception:
        logger.exception("Kafka health check failed")
        return False


# ---------- Publish Ingestion Event ----------

def publish_ingestion_event(
    document_id: int,
    workspace_id: int
):

    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": "document.ingestion.requested",
        "document_id": document_id,
        "workspace_id": workspace_id,
        "created_at": datetime.now(
            timezone.utc
        ).isoformat()
    }

    delivery = {
        "success": False,
        "error": None
    }

    def delivery_callback(error, message):

        if error is not None:
            delivery["error"] = str(error)
            return

        delivery["success"] = True

        logger.info(
            "Event delivered: topic=%s partition=%s offset=%s",
            message.topic(),
            message.partition(),
            message.offset()
        )

    try:
        producer = Producer({
    "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
    "client.id": "rag-api",
    "acks": "all",
    "enable.idempotence": True,
    "message.timeout.ms": 10000,
    "broker.address.family": "v4"
})

        producer.produce(
            topic=KAFKA_INGESTION_TOPIC,
            key=str(document_id).encode("utf-8"),
            value=json.dumps(event).encode("utf-8"),
            on_delivery=delivery_callback
        )

        remaining = producer.flush(timeout=12)

        if remaining > 0 or not delivery["success"]:
            raise KafkaPublishError(
                delivery["error"]
                or "Kafka delivery could not be confirmed"
            )

        return event

    except Exception as exc:
        raise KafkaPublishError(
            "Failed to publish ingestion event"
        ) from exc
