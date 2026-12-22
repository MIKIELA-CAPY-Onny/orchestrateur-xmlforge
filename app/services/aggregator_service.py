"""
app/services/aggregator_service.py
==================================
Service d'agrégation : fusionne les réponses de plusieurs étapes d'un flux
(ou de plusieurs microservices) en une charge utile consolidée unique.
"""

from typing import Any, Optional

from app.core.exceptions import OrchestrationError
from app.core.logging_config import get_logger

logger = get_logger("app.services.aggregator")


class AggregatorService:
    """Agrégateur de réponses d'orchestration."""

    def aggregate_step_results(
        self,
        step_results: dict[str, Any],
        strategy: str = "MERGE",
        include_input: bool = False,
        input_payload: Optional[Any] = None,
    ) -> dict[str, Any]:
        """
        Fusionne les résultats nommés des étapes d'un flux en un dictionnaire unique.

        Stratégies supportées :
          - MERGE   : fusion à plat des champs de chaque étape (les clés d'étape
                      sont préfixées si collision).
          - NESTED  : conserve la structure { nom_etape: resultat }.
          - FIRST   : ne restitue que le premier résultat disponible.
          - LAST    : ne restitue que le dernier résultat disponible.
        """
        if not isinstance(step_results, dict):
            raise OrchestrationError("Les resultats d'etapes a agreger doivent etre un dictionnaire.")

        normalized = (strategy or "MERGE").strip().upper()

        if normalized == "NESTED":
            return dict(step_results)

        if normalized == "FIRST":
            for value in step_results.values():
                return value if isinstance(value, dict) else {"result": value}
            return {}

        if normalized == "LAST":
            values = list(step_results.values())
            if not values:
                return {}
            last = values[-1]
            return last if isinstance(last, dict) else {"result": last}

        # Stratégie MERGE (par défaut) : fusion à plat avec détection de collision
        merged: dict[str, Any] = {}
        if include_input and input_payload is not None:
            if isinstance(input_payload, dict):
                merged.update(input_payload)
            else:
                merged["input"] = input_payload

        for step_name, value in step_results.items():
            if not isinstance(value, dict):
                if step_name in merged:
                    merged[f"{step_name}_result"] = value
                else:
                    merged[step_name] = value
                continue
            for key, val in value.items():
                if key in merged:
                    merged[f"{step_name}.{key}"] = val
                else:
                    merged[key] = val
        return merged

    def aggregate_parallel_results(
        self,
        results: list[Any],
        step_names: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """
        Agrège les résultats d'un groupe d'étapes exécutées en parallèle.
        Les résultats d'exception sont convertis en entrées d'erreur.
        """
        aggregated: dict[str, Any] = {}
        for idx, result in enumerate(results):
            name = step_names[idx] if step_names and idx < len(step_names) else f"step_{idx + 1}"
            if isinstance(result, Exception):
                aggregated[name] = {"error": str(result)}
            else:
                aggregated[name] = result
        return aggregated


def get_aggregator_service() -> AggregatorService:
    """Restitue l'instance partagée du service d'agrégation."""
    global _aggregator_instance
    try:
        return _aggregator_instance  # type: ignore[name-defined]
    except NameError:
        _aggregator_instance = AggregatorService()  # type: ignore[name-defined]
        return _aggregator_instance  # type: ignore[name-defined]


__all__ = ["AggregatorService", "get_aggregator_service"]
