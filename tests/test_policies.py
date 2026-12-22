"""
tests/test_policies.py
======================
Tests des algorithmes de Load Balancing, de Retry et de Routage dynamique.
"""

import asyncio
import unittest
from unittest.mock import MagicMock

from app.services.load_balancer_service import LoadBalancerService
from app.services.retry_service import RetryService
from app.services.routing_service import RoutingService


class TestPoliciesServices(unittest.TestCase):
    """Tests des services de politiques d'infrastructure."""

    def test_load_balancer_round_robin(self):
        """Vérifie l'alternance cyclique de l'algorithme ROUND_ROBIN."""
        mock_registry = MagicMock()
        mock_registry.list_instances_by_microservice.return_value = [
            {"id": 1, "instance_code": "inst-1", "host": "127.0.0.1", "port": 8081, "status": "UP", "weight": 1},
            {"id": 2, "instance_code": "inst-2", "host": "127.0.0.1", "port": 8082, "status": "UP", "weight": 1},
        ]
        mock_policy = MagicMock()
        mock_policy.get_active_lb_policy.return_value = {"policy_type": "ROUND_ROBIN"}

        lb_service = LoadBalancerService(registry_repo=mock_registry, policy_repo=mock_policy)

        first = lb_service.select_instance(1)
        second = lb_service.select_instance(1)
        third = lb_service.select_instance(1)

        self.assertEqual(first["id"], 1)
        self.assertEqual(second["id"], 2)
        self.assertEqual(third["id"], 1)

    def test_routing_service_evaluation(self):
        """Vérifie l'évaluation de règles de routage basées sur le contexte."""
        mock_policy = MagicMock()
        mock_policy.list_routing_rules.return_value = [
            {
                "rule_name": "route_vip_customers",
                "condition_expr": "input.get('amount', 0) > 1000",
                "target_microservice_id": 99,
                "is_active": True,
            }
        ]

        routing = RoutingService(policy_repo=mock_policy)

        # Cas 1 : Condition vérifiée -> Cible 99
        target_vip = routing.resolve_target_microservice(source_microservice_id=1, payload_context={"amount": 1500})
        self.assertEqual(target_vip, 99)

        # Cas 2 : Condition non vérifiée -> Conserve la source 1
        target_std = routing.resolve_target_microservice(source_microservice_id=1, payload_context={"amount": 100})
        self.assertEqual(target_std, 1)

    def test_retry_service_success_on_first_try(self):
        """Vérifie l'exécution réussie dès la première tentative."""
        mock_policy = MagicMock()
        mock_policy.get_active_retry_policy.return_value = {"max_attempts": 3, "delay_ms": 100, "backoff_factor": 1.0}

        retry_service = RetryService(policy_repo=mock_policy)

        async def _test_coro():
            async def _operation():
                return {"result": "OK"}

            res, attempts = await retry_service.execute_with_retry(
                microservice_id=1,
                operation_func=_operation,
            )
            self.assertEqual(res["result"], "OK")
            self.assertEqual(attempts, 1)

        asyncio.run(_test_coro())


if __name__ == "__main__":
    unittest.main()