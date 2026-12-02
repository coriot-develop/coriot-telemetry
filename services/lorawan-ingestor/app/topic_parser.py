import logging
import re


logger = logging.getLogger(__name__)


UPLINK_TOPIC_PATTERN = re.compile(
    r"^application/(?P<application_id>[^/]+)/device/(?P<dev_eui>[^/]+)/event/up$"
)


def parse_uplink_topic(topic: str) -> dict[str, str] | None:
    match = UPLINK_TOPIC_PATTERN.match(topic)
    if not match:
        logger.warning("Skipping message with unexpected topic format: %s", topic)
        return None

    return {
        "application_id": match.group("application_id"),
        "dev_eui": match.group("dev_eui"),
    }
