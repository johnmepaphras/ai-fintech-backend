from app.validators.request_dto import MessageRequest


def load_response(input: MessageRequest, ai_response: str = None):
    """
    Response structure
    """
    if not ai_response:
        ai_response = "Its taking longer than usual, please try again"

    response = {
        "response": ai_response,
        "persona": input["persona"],
        "roomId": input["rId"],
        "tId": input["tId"],
        "msgId": input["mId"],
        "userId": input["uId"],
        "t": "presignup",
        "utype": input["utype"],
        "total_tokens": 0,
        "total_cost": 0.0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
    }
    return response
