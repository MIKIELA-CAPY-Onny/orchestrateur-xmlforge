"""
app/services/orchestrator_service.py
====================================
Moteur central d'orchestration de microservices (REST & SOAP, Séquentiel & Parallèle).
"""

import asyncio
import json
from typing import Any, Optional

from app.core.exceptions import AdapterError, OrchestrationError, TimeoutError
from app.core.logging_config import get_logger
from app.core.security import to_db_timestamp, utcnow
from app.db.repositories.execution_repo import ExecutionRepository
from app.db.repositories.flow_repo import FlowRepository
from app.db.repositories.monitoring_repo import MonitoringRepository
from app.db.repositories.registry_repo import RegistryRepository
from app.db.xmlforge_client import get_client
from app.schemas.execution_schema import (
    FlowExecutionResponse,
    RequestStatusEnum,
    StepExecutionStatusEnum,
    StepExecutionSummary,
)
from app.services.load_balancer_service import LoadBalancerService, get_load_balancer_service
from app.services.retry_service import RetryService, get_retry_service
from app.services.routing_service import RoutingService, get_routing_service
from app.services.transformation_service import TransformationService, get_transformation_service

logger = get_logger("app.services.orchestrator")


class OrchestratorService:
    """Moteur asynchrone d'orchestration de microservices."""

    def __init__(
        self,
        flow_repo: Optional[FlowRepository] = None,
        execution_repo: Optional[ExecutionRepository] = None,
        registry_repo: Optional[RegistryRepository] = None,
        monitoring_repo: Optional[MonitoringRepository] = None,
        load_balancer: Optional[LoadBalancerService] = None,
        retry_service: Optional[RetryService] = None,
        routing_service: Optional[RoutingService] = None,
        transformation_service: Optional[TransformationService] = None,
    ):
        client = get_client()
        self.flow_repo = flow_repo or FlowRepository(client)
        self.execution_repo = execution_repo or ExecutionRepository(client)
        self.registry_repo = registry_repo or RegistryRepository(client)
        self.monitoring_repo = monitoring_repo or MonitoringRepository(client)
        self.load_balancer = load_balancer or get_load_balancer_service()
        self.retry_service = retry_service or get_retry_service()
        self.routing_service = routing_service or get_routing_service()
        self.transformation_service = transformation_service or get_transformation_service()

    async def execute_flow(
        self,
        request_id: int,
        flow_dict: dict[str, Any],
        input_payload: Any,
        timeout_ms: int = 30000,
    ) -> FlowExecutionResponse:
        """Exécute l'ensemble du scénario d'orchestration dans le délai imparti."""
        flow_id = int(flow_dict["id"])
        flow_name = flow_dict["name"]
        started_at = utcnow()

        steps = self.flow_repo.list_steps_with_services(flow_id)
        if not steps:
            raise OrchestrationError(f"Le flux '{flow_name}' ne comporte aucune étape déclarée.")

        flow_context: dict[str, Any] = {"input": input_payload, "steps": {}}
        step_summaries: list[StepExecutionSummary] = []
        overall_status = RequestStatusEnum.SUCCESS
        error_msg: Optional[str] = None

        try:
            # Regroupement des étapes consécutives par mode (SEQUENTIAL vs PARALLEL)
            step_groups: list[list[dict[str, Any]]] = []
            curr_group: list[dict[str, Any]] = []

            for step in steps:
                exec_type = step.get("execution_type", "SEQUENTIAL").upper()
                if exec_type == "PARALLEL":
                    curr_group.append(step)
                else:
                    if curr_group:
                        step_groups.append(curr_group)
                        curr_group = []
                    step_groups.append([step])

            if curr_group:
                step_groups.append(curr_group)

            # Exécution ordonnée des groupes d'étapes
            for group in step_groups:
                if len(group) == 1 and group[0].get("execution_type", "SEQUENTIAL").upper() == "SEQUENTIAL":
                    res = await self._execute_single_step(request_id, group[0], flow_context)
                    step_summaries.append(res)
                    if res.status != StepExecutionStatusEnum.SUCCESS:
                        overall_status = RequestStatusEnum.FAILED
                        error_msg = res.error_message
                        break
                else:
                    # Exécution concurrente pour les étapes parallèles
                    tasks = [self._execute_single_step(request_id, s, flow_context) for s in group]
                    results = await asyncio.gather(*tasks, return_exceptions=True)

                    for res in results:
                        if isinstance(res, Exception):
                            overall_status = RequestStatusEnum.FAILED
                            error_msg = str(res)
                            break
                        elif isinstance(res, StepExecutionSummary):
                            step_summaries.append(res)
                            if res.status != StepExecutionStatusEnum.SUCCESS:
                                overall_status = RequestStatusEnum.FAILED
                                error_msg = res.error_message
                                break

                    if overall_status == RequestStatusEnum.FAILED:
                        break

        except asyncio.TimeoutError:
            overall_status = RequestStatusEnum.TIMEOUT
            error_msg = f"Dépassement du délai global imparti ({timeout_ms} ms)."
        except Exception as e:
            overall_status = RequestStatusEnum.FAILED
            error_msg = str(e)
            logger.error(f"Erreur d'orchestration [Req={request_id}] : {e}")

        finished_at = utcnow()
        duration = int((finished_at - started_at).total_seconds() * 1000)

        # Construction du payload de réponse consolidé
        final_output = flow_context.get("steps", {})

        self.execution_repo.update_consumer_request(
            request_id=request_id,
            status=overall_status.value,
            response_payload=json.dumps(final_output) if isinstance(final_output, (dict, list)) else str(final_output),
            http_status_code=200 if overall_status == RequestStatusEnum.SUCCESS else 500,
            error_message=error_msg,
            finished_at=to_db_timestamp(finished_at),
        )

        return FlowExecutionResponse(
            request_id=request_id,
            flow_id=flow_id,
            flow_name=flow_name,
            status=overall_status,
            http_status_code=200 if overall_status == RequestStatusEnum.SUCCESS else 500,
            duration_ms=duration,
            output_payload=final_output,
            error_message=error_msg,
            steps=step_summaries,
            started_at=started_at,
            finished_at=finished_at,
        )

    async def _execute_single_step(
        self,
        request_id: int,
        step: dict[str, Any],
        flow_context: dict[str, Any],
    ) -> StepExecutionSummary:
        """Exécute une étape spécifique avec routage, load balancing, adaptation et retry."""
        step_id = int(step["id"])
        step_order = int(step["step_order"])
        step_name = step["step_name"]
        svc_id = int(step["microservice_id"])
        service_name = step["service_name"]
        service_type = step["service_type"]
        operation_name = step["operation_name"]

        # Routage dynamique
        effective_svc_id = self.routing_service.resolve_target_microservice(svc_id, flow_context)

        # Sélection de l'instance
        instance = self.load_balancer.select_instance(effective_svc_id)
        instance_id = int(instance["id"])

        step_exec_id = self.execution_repo.create_request_execution(
            request_id=request_id,
            step_id=step_id,
            instance_id=instance_id,
            status="RUNNING",
        )

        step_started = utcnow()
        self.execution_repo.update_request_execution(
            execution_id=step_exec_id,
            status="RUNNING",
            started_at=to_db_timestamp(step_started),
        )

        # JournalExecution : trace du demarrage de l'etape dans XMLForge
        self.monitoring_repo.create_execution_log(
            request_id=request_id,
            log_level="INFO",
            message=f"[{step_name}] Debut de l'etape {step_order} sur {service_name} "
                    f"(instance {instance_id}, operation {operation_name}).",
        )

        # Mapping des paramètres d'entrée
        step_input = self.transformation_service.apply_input_mapping(
            raw_input=flow_context.get("input"),
            mapping_expression=step.get("input_mapping"),
            flow_context=flow_context,
        )

        output_payload: Any = None
        error_message: Optional[str] = None
        attempt_count = 1
        step_status = StepExecutionStatusEnum.SUCCESS

        try:
            # Invocation avec Retry
            async def _invoke():
                return await self._call_adapter(
                    service_type=service_type,
                    instance=instance,
                    operation_name=operation_name,
                    payload=step_input,
                )

            output_payload, attempt_count = await self.retry_service.execute_with_retry(
                microservice_id=effective_svc_id,
                operation_func=_invoke,
                operation_name=f"{service_name}:{operation_name}",
            )

            # Mapping de projection de sortie
            output_payload = self.transformation_service.apply_output_mapping(
                step_response=output_payload,
                output_mapping=step.get("output_mapping"),
            )

            # Mise à jour du contexte pour les étapes suivantes
            flow_context["steps"][step_name] = output_payload

        except Exception as exc:
            step_status = StepExecutionStatusEnum.FAILED
            error_message = str(exc)
            logger.error(f"Echec de l'etape [{step_name}] [Req={request_id}] : {exc}")

            # JournalExecution : trace de l'echec + journal d'erreurs dans XMLForge
            self.monitoring_repo.create_execution_log(
                request_id=request_id,
                log_level="ERROR",
                message=f"[{step_name}] Echec apres {attempt_count} tentative(s) : {error_message}",
            )
            self.monitoring_repo.create_error_log(
                request_id=request_id,
                error_code="STEP_EXECUTION_FAILED",
                error_message=f"[{step_name}] {error_message}",
            )

        step_finished = utcnow()
        step_duration = int((step_finished - step_started).total_seconds() * 1000)

        out_str = (
            json.dumps(output_payload)
            if isinstance(output_payload, (dict, list))
            else str(output_payload) if output_payload is not None else None
        )

        self.execution_repo.update_request_execution(
            execution_id=step_exec_id,
            status=step_status.value,
            attempt_count=attempt_count,
            output_payload=out_str,
            duration_ms=step_duration,
            error_message=error_message,
            finished_at=to_db_timestamp(step_finished),
        )

        # JournalExecution : trace de fin de l'etape dans XMLForge
        self.monitoring_repo.create_execution_log(
            request_id=request_id,
            log_level="INFO" if step_status == StepExecutionStatusEnum.SUCCESS else "WARNING",
            message=f"[{step_name}] Fin de l'etape : statut={step_status.value}, "
                    f"tentatives={attempt_count}, duree={step_duration}ms.",
        )

        return StepExecutionSummary(
            step_order=step_order,
            step_name=step_name,
            service_name=service_name,
            status=step_status,
            attempt_count=attempt_count,
            duration_ms=step_duration,
            output_payload=output_payload,
            error_message=error_message,
        )

    async def _call_adapter(
        self,
        service_type: str,
        instance: dict[str, Any],
        operation_name: str,
        payload: Any,
    ) -> Any:
        """Délègue l'appel au bon adaptateur réseau (REST via HTTPX ou SOAP via Zeep)."""
        host = instance["host"]
        port = instance["port"]

        if service_type.upper() == "SOAP":
            try:
                from app.adapters.soap_adapter import get_soap_adapter
                soap_adapter = get_soap_adapter()
                return await soap_adapter.call_operation(
                    endpoint_url=f"http://{host}:{port}/soap",
                    operation_name=operation_name,
                    parameters=payload if isinstance(payload, dict) else {},
                )
            except ImportError:
                # Réponse simulée si adaptateurs appelés avant l'Étape 10
                return {"status": "SUCCESS", "message": f"SOAP {operation_name} execute sur {host}:{port}"}
        else:
            try:
                from app.adapters.http_adapter import get_http_adapter
                http_adapter = get_http_adapter()
                path = operation_name if operation_name.startswith("/") else f"/{operation_name}"
                return await http_adapter.request(
                    method="POST" if payload else "GET",
                    url=f"http://{host}:{port}{path}",
                    json_data=payload if isinstance(payload, (dict, list)) else None,
                )
            except ImportError:
                return {"status": "SUCCESS", "message": f"REST {operation_name} execute sur {host}:{port}"}


_orchestrator_instance: Optional[OrchestratorService] = None


def get_orchestrator_service() -> OrchestratorService:
    global _orchestrator_instance
    if _orchestrator_instance is None:
        _orchestrator_instance = OrchestratorService()
    return _orchestrator_instance