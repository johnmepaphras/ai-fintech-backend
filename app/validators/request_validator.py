import logging
from fastapi import HTTPException

from app.validators.request_dto import MessageRequest

logger = logging.getLogger(__name__)


# message is coming from SQS polling service
def validate_request(message, LOCAL_DEVELOPMENT: bool = False):
    """
    validate incoming azure queue message
    """
    try:
        logger.warning(message)
        input_body: MessageRequest = message["content"]
        missing_keys = []
        for key in ["msg", "uId", "rId", "mId", "persona", "tId", "utype"]:
            if key not in input_body.keys():
                missing_keys.append(key)

        if missing_keys:
            missing_keys_str = ";".join(missing_keys)
            logging.error("Invalid message (no %s): %s", missing_keys_str, message)
            return {}, True

        optional_fields = [
            "type",
            "fileId",
            "format_type",
            "rtype",
            "cId",
            "role",
            "pId",
            "cat",
        ]
        for key in optional_fields:
            if key in input_body:
                logger.debug(
                    f"Optional field '{key}' exists with value: {input_body[key]}"
                )

        # process input body
        if ":" in input_body["utype"]:
            logger.warning("Received message type: %s", input_body["utype"])

            utype = input_body["utype"].split(":")[0].strip()
            api_reponse_type = input_body["utype"].split(":")[1].strip()
            input_body["utype"] = utype
            input_body["api_reponse_type"] = api_reponse_type

            return input_body, True

        if input_body["persona"] == "WhatsApp Pre-Signup":
            input_body["persona"] = "whatsapp"

    except Exception as err:
        raise HTTPException(status_code=400, detail=f"Unexpected error: {str(err)}")

    return input_body


def load_config(input_body: MessageRequest):
    """
    Load graph config
    """
    config = {
        "recursion_limit": 5000,
        "configurable": {
            "user_id": input_body["uId"],
            "message_id": input_body["mId"],
            "room_id": input_body["rId"],
            # Checkpoints are accessed by thread_id
            "thread_id": input_body["tId"],
            "persona": input_body["persona"],
            # optional fields if they exist
            "type": input_body["type"] if "type" in input_body else None,
            "fileId": input_body["fileId"] if "fileId" in input_body else None,
            "format_type": input_body["format_type"]
            if "format_type" in input_body
            else None,
            "rtype": input_body["rtype"] if "rtype" in input_body else None,
            "role": input_body["role"] if "role" in input_body else None,
            "client_id": input_body["cId"] if "cId" in input_body else None,
            "pod_id": input_body["pId"] if "pId" in input_body else None,
            "category": input_body["cat"] if "cat" in input_body else None,
            "search_kwargs": {
                "k": 3,
                "score_threshold": 0.1,
                "filter": {"user_type": input_body["persona"]},
            },
        },
    }
    return config, input_body["persona"]
