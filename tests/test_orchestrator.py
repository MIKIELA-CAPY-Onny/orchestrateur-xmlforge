"""
tests/test_orchestrator.py
===========================
Tests d'exécution du moteur d'orchestration et transformations de données.
"""

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock

from app.schemas.execution_schema import RequestStatusEnum
from app.services.orchestrator_service import OrchestratorService
from app.services.transformation_service import TransformationService


class TestOrchestratorEngine(unittest.TestCase):
    """Tests du moteur d'orchestration et des transformations."""

    def test_transformation_service_placeholders(self):
        """Vérifie le remplacement des variables ${input.champ} dans les mappings."""
        transformer = TransformationService()
        context = {
            "input": {"user_id": 101, "item_id": "ITM-9001"},
            "steps": {"verify_user": {"tier": "PREMIUM"}},
        }

        mapping_expr = '{"client_id": "${input.user_id}", "category": "${steps.verify_user.tier}"}'
        resolved = transformer.apply_input_mapping(None, mapping_expr, context)

        self.assertIsInstance(resolved, dict)
        self.assertEqual(resolved["client_id"], "101")
        self.assertEqual(resolved["category"], "PREMIUM")

    def test_orchestration_execution_mocked_flow(self):
        """Vérifie l'exécution d'un flux séquentiel complet avec étapes bouchonnées."""
        mock_flow_repo = MagicMock()
        mock_flow_repo.list_steps_with_services.return_value = [
            {
                "id": 10,
                "step_order": 1,
                "step_name": "step_users",
                "microservice_id": 1,
                "service_name": "svc-users",
                "service_type": "REST",
                "operation_name": "/api/users/verify",
                "execution_type": "SEQUENTIAL",
                "input_mapping": None,
                "output_mapping": None,
            }
        ]

        mock_exec_repo = MagicMock()
        mock_exec_repo.create_request_execution.return_value = 501

        mock_lb = MagicMock()
        mock_lb.select_instance.return_value = {"id": 1, "host": "127.0.0.1", "port": 8081}

        mock_retry = MagicMock()

        async def _fake_retry(microservice_id, operation_func, operation_name):
            return {"valid": True, "status": "VERIFIED"}, 1

        mock_retry.execute_with_retry = AsyncMock(side_effect=_fake_retry)

        mock_monitoring = MagicMock()

        orchestrator = OrchestratorService(
            flow_repo=mock_flow_repo,
            execution_repo=mock_exec_repo,
            monitoring_repo=mock_monitoring,
            load_balancer=mock_lb,
            retry_service=mock_retry,
        )

        flow_dict = {"id": 1, "name": "flow-unit-test", "timeout_ms": 10000}

        async def _run():
            return await orchestrator.execute_flow(
                request_id=201,
                flow_dict=flow_dict,
                input_payload={"user_id": 101},
            )

        result = asyncio.run(_run())

        self.assertEqual(result.status, RequestStatusEnum.SUCCESS)
        self.assertEqual(len(result.steps), 1)
        self.assertEqual(result.steps[0].step_name, "step_users")


if __name__ == "__main__":
    unittest.main()