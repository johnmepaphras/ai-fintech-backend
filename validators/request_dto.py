from typing_extensions import TypedDict, NotRequired

class MessageRequest(TypedDict):
    uId: str    # user id
    mId: str    # message id
    rId: str    # room id
    tId: str    # thread id
    persona: str   # from key names type
    msg: str
    utype: str
    api_reponse_type: str
    fileId: NotRequired[str]  # Optional field
    format_type: NotRequired[str]  # Optional field
    rtype: NotRequired[str]
