"""
tests/test_flows.py
===================
Tests de validation des flux d'orchestration et import/export XML.
"""

import unittest

from lxml import etree

from app.schemas.flow_schema import (
    FlowStepCreate,
    OrchestrationFlowCreate,
    StepExecutionTypeEnum,
)


class TestFlowsValidation(unittest.TestCase):
    """Tests de validation des structures de flux."""

    def test_flow_creation_with_ordered_steps(self):
        """Vérifie la création d'un flux valide avec étapes ordonnées."""
        flow = OrchestrationFlowCreate(
            name="flow-test-order",
            display_name="Flux de Test",
            description="Scénario de test",
            timeout_ms=30000,
            is_active=True,
            steps=[
                FlowStepCreate(
                    step_order=1,
                    step_name="verify_user",
                    microservice_id=1,
                    operation_name="verifyUser",
                    execution_type=StepExecutionTypeEnum.SEQUENTIAL,
                ),
                FlowStepCreate(
                    step_order=2,
                    step_name="reserve_item",
                    microservice_id=2,
                    operation_name="reserveItem",
                    execution_type=StepExecutionTypeEnum.SEQUENTIAL,
                ),
            ],
        )
        self.assertEqual(len(flow.steps), 2)
        self.assertEqual(flow.steps[0].step_order, 1)
        self.assertEqual(flow.steps[1].step_order, 2)

    def test_flow_duplicate_step_order_rejection(self):
        """Vérifie le rejet d'un flux comportant des numéros d'étape en doublon."""
        with self.assertRaises(ValueError):
            OrchestrationFlowCreate(
                name="flow-bad-order",
                display_name="Flux Invalide",
                steps=[
                    FlowStepCreate(
                        step_order=1,
                        step_name="step_a",
                        microservice_id=1,
                        operation_name="opA",
                    ),
                    FlowStepCreate(
                        step_order=1,  # Doublon
                        step_name="step_b",
                        microservice_id=2,
                        operation_name="opB",
                    ),
                ],
            )

    def test_xml_flow_document_parsing(self):
        """Vérifie l'analyse syntaxique d'une définition de flux au format XML."""
        xml_sample = """<?xml version="1.0" encoding="UTF-8"?>
        <flow id="flow-sample" timeoutMs="25000" active="true">
            <displayName>Flux E-Commerce</displayName>
            <steps>
                <step order="1" name="step1" service="svc-users" operation="verifyUser" type="SEQUENTIAL"/>
            </steps>
        </flow>
        """
        root = etree.fromstring(xml_sample.encode("utf-8"))
        self.assertEqual(root.get("id"), "flow-sample")
        self.assertEqual(root.get("timeoutMs"), "25000")
        self.assertEqual(root.find("displayName").text, "Flux E-Commerce")


if __name__ == "__main__":
    unittest.main()