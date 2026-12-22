"""
mock_microservices/ms_users/__init__.py
=======================================
Package du mock microservice REST Utilisateurs (Port 8081).
"""

from mock_microservices.ms_users.main import app

__all__ = ["app"]