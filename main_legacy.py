"""
AI FinTech Backend - Main Application Entry Point (Legacy Wrapper)

This file provides backward compatibility for existing scripts and documentation.
The actual application is defined in app/main.py
"""

# Import the app from the new location
from app.main import app

# Re-export for backward compatibility
__all__ = ["app"]
