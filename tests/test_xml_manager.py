"""
tests/test_xml_manager.py
=========================
Tests unitaires du gestionnaire de collections XML et du moteur XQuery.
"""

import unittest
from pathlib import Path

from app.db.xml_manager import XmlManager


class TestXmlManager(unittest.TestCase):
    """Tests du parseur XML et du moteur d'évaluation XQuery."""

    def setUp(self):
        self.xml_mgr = XmlManager()

    def test_xml_parsing_strict(self):
        """Vérifie le parsing d'un document XML valide."""
        xml_content = "<root><service id='svc-1'><name>TestService</name></service></root>"
        root = self.xml_mgr.parse_xml(xml_content, strict=True)
        self.assertEqual(root.tag, "root")
        self.assertEqual(root.find("service/name").text, "TestService")

    def test_find_service_by_name_query(self):
        """Vérifie l'évaluation de la requête XQuery find_service_by_name.xq."""
        # Injection d'une collection virtuelle en mémoire
        virtual_doc = """<?xml version="1.0" encoding="UTF-8"?>
        <services>
            <service id="svc-users" name="svc-users" type="REST">
                <name>svc-users</name>
                <displayName>Service Utilisateurs</displayName>
                <baseUrl>http://127.0.0.1:8081</baseUrl>
            </service>
            <service id="svc-pay" name="svc-pay" type="SOAP">
                <name>svc-pay</name>
                <displayName>Service Paiement</displayName>
                <baseUrl>http://127.0.0.1:8083</baseUrl>
            </service>
        </services>
        """
        self.xml_mgr.set_virtual_collection("services", virtual_doc)

        results = self.xml_mgr.find_service_by_name("svc-users")
        self.assertTrue(len(results) >= 1)
        self.assertEqual(results[0].get("id"), "svc-users")
        self.assertEqual(results[0].get("name"), "svc-users")

    def test_get_wsdl_operations_query(self):
        """Vérifie l'extraction des opérations WSDL par XQuery."""
        wsdl_doc = """<?xml version="1.0" encoding="UTF-8"?>
        <wsdl:definitions name="TestWsdl"
            targetNamespace="http://orchestrateur.local/pay"
            xmlns:wsdl="http://schemas.xmlsoap.org/wsdl/"
            xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/">
            <wsdl:portType name="TestPortType">
                <wsdl:operation name="processPayment">
                    <wsdl:input message="tns:processPaymentRequestMessage"/>
                    <wsdl:output message="tns:processPaymentResponseMessage"/>
                </wsdl:operation>
            </wsdl:portType>
        </wsdl:definitions>
        """
        self.xml_mgr.set_virtual_collection("wsdl", wsdl_doc)

        ops = self.xml_mgr.get_wsdl_operations("wsdl/virtual.wsdl")
        self.assertTrue(len(ops) >= 1)
        self.assertEqual(ops[0].get("name"), "processPayment")


if __name__ == "__main__":
    unittest.main()