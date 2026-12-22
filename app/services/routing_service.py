"""
app/services/routing_service.py
===============================
Service d'évaluation des règles de routage dynamique basées sur le contenu de la requête.
"""

from typing import Any, Optional

from app.core.logging_config import get_logger
from app.db.repositories.policy_repo import PolicyRepository
from app.db.xmlforge_client import get_client

logger = get_logger("app.services.routing")


class RoutingService:
    """Évaluateur de règles de routage de microservices."""

    def __init__(self, policy_repo: Optional[PolicyRepository] = None):
        client = get_client()
        self.policy_repo = policy_repo or PolicyRepository(client)

    def resolve_target_microservice(
        self,
        source_microservice_id: int,
        payload_context: dict[str, Any],
    ) -> int:
        """
        Évalue les règles de routage ordonnées par priorité.
        Renvoie l'ID du microservice de destination (soit la cible routée, soit la source par défaut).
        """
        rules = self.policy_repo.list_routing_rules(source_microservice_id)
        active_rules = [r for r in rules if r.get("is_active")]

        for rule in active_rules:
            expr = rule.get("condition_expr", "").strip()
            if not expr:
                continue

            try:
                # Évaluation sécurisée dans un environnement restreint
                safe_context = {"input": payload_context, "payload": payload_context}
                matches = bool(eval(expr, {"__builtins__": {}}, safe_context))
                if matches:
                    target_id = int(rule["target_microservice_id"])
                    logger.info(
                        f"Regle de routage appliquee [{rule['rule_name']}] : "
                        f"Service {source_microservice_id} -> Service {target_id}"
                    )
                    return target_id
            except Exception as e:
                logger.warning(f"Erreur d'evaluation de la regle de routage [{rule['rule_name']}] : {e}")

        return source_microservice_id


def get_routing_service() -> RoutingService:
    return RoutingService()