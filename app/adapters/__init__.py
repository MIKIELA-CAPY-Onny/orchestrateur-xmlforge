"""
app/adapters/__init__.py
========================
Point d'entrée du package des adaptateurs de protocoles réseau.
Exporte les clients asynchrones REST et SOAP.
"""

from app.adapters.base_adapter import BaseAdapter
from app.adapters.http_adapter import HttpAdapter, get_http_adapter
from app.adapters.soap_adapter import SoapAdapter, get_soap_adapter

__all__ = [
    "BaseAdapter",
    "HttpAdapter",
    "get_http_adapter",
    "SoapAdapter",
    "get_soap_adapter",
]