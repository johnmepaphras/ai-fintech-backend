"""
error handling, app side
"""

import logging
from fastapi import HTTPException

logger = logging.getLogger(__name__)


def check_value(value):
    """
    Checks value if none
    """
    if not value:
        msg = f"{value} is not defined"
        logging.error(msg)
        raise HTTPException(status_code=404, detail=msg)
