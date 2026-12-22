"""
tests/test_registry.py
======================
Tests du registre des microservices, instances, endpoints et contrats WSDL.
"""

import unittest

from app.schemas.registry_schema import (
    HttpMethodEnum,
    InstanceStatusEnum,
    MicroserviceCreate,
    ServiceEndpointCreate,
    ServiceInstanceCreate,
    ServiceStatusEnum,
    ServiceTypeEnum,
)


class TestRegistrySchemas(unittest.TestCase):
    """Tests de validation des schémas Pydantic du registre."""

    def test_microservice_create_validation(self):
        """Vérifie la création valide d'un microservice REST."""
        svc = MicroserviceCreate(
            provider_id=1,
            category_id=1,
            name="svc-test-users",
            display_name="Service Utilisateurs Test",
            service_type=ServiceTypeEnum.REST,
            base_url="http://127.0.0.1:8081",
            version="1.0.0",
            status=ServiceStatusEnum.ACTIVE,
        )
        self.assertEqual(svc.name, "svc-test-users")
        self.assertEqual(svc.service_type, ServiceTypeEnum.REST)

    def test_microservice_invalid_url(self):
        """Vérifie le rejet d'une URL de base non conforme."""
        with self.assertRaises(ValueError):
            MicroserviceCreate(
                provider_id=1,
                name="svc-bad",
                display_name="Bad Service",
                base_url="ftp://invalid-url",
            )

    def test_service_instance_validation(self):
        """Vérifie la déclaration d'une instance avec port et poids valides."""
        inst = ServiceInstanceCreate(
            microservice_id=1,
            instance_code="users-01",
            host="127.0.0.1",
            port=8081,
            status=InstanceStatusEnum.UP,
            weight=5,
        )
        self.assertEqual(inst.port, 8081)
        self.assertEqual(inst.weight, 5)

    def test_service_endpoint_path_normalization(self):
        """Vérifie que les chemins d'accès relatifs sont préfixés par '/'."""
        ep = ServiceEndpointCreate(
            microservice_id=1,
            path="api/users/verify",
            http_method=HttpMethodEnum.POST,
            operation_name="verifyUser",
        )
        self.assertEqual(ep.path, "/api/users/verify")


if __name__ == "__main__":
    unittest.main()