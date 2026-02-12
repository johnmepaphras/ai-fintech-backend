from typing_extensions import TypedDict

class MessageResponse(TypedDict):
    t: str # 'response'
    persona : str
    userId: str
    roomId: str
    tId: str 
    msgId: str
    response: str
    total_tokens: int
    total_cost : int
    prompt_tokens: int
    completion_tokens: int
    utype: str # whatsapp, web
