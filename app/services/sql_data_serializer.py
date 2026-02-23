import json
from datetime import date, datetime
from decimal import Decimal


def serialize_sqlalchemy_result(result):
    # result is a SQLAlchemy CursorResult
    column_names = result.keys()
    
    # Convert rows to dictionaries
    data = [dict(zip(column_names, row)) for row in result]
    
    # Use a custom encoder for dates/decimals
    return json.dumps(data, default=str, indent=4)
