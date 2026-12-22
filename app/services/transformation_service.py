"""
app/services/transformation_service.py
======================================
Service de transformation de données, mapping de paramètres et conversions JSON/XML.
"""

import json
import re
from typing import Any, Optional

from lxml import etree

from app.core.logging_config import get_logger

logger = get_logger("app.services.transformation")


class TransformationService:
    """Moteur de transformation de formats et de projection de données."""

    def apply_input_mapping(
        self,
        raw_input: Any,
        mapping_expression: Optional[str],
        flow_context: dict[str, Any],
    ) -> Any:
        """
        Injecte les variables du contexte global dans le payload de l'étape.
        Prend en charge les templates ${input.var} et ${step_1.result.field}.
        """
        if not mapping_expression:
            return raw_input

        mapping_str = mapping_expression.strip()

        # Remplacement des variables contextuelles ${chemin}
        def _replace_placeholder(match: re.Match) -> str:
            path = match.group(1).split(".")
            curr = flow_context
            for segment in path:
                if isinstance(curr, dict) and segment in curr:
                    curr = curr[segment]
                else:
                    return ""
            return str(curr)

        resolved_str = re.sub(r"\$\{([^}]+)\}", _replace_placeholder, mapping_str)

        if resolved_str.startswith(("{", "[")):
            try:
                return json.loads(resolved_str)
            except Exception:
                pass

        return resolved_str

    def apply_output_mapping(
        self,
        step_response: Any,
        output_mapping: Optional[str],
    ) -> Any:
        """Filtre ou projette la réponse d'une étape selon le schéma configuré."""
        if not output_mapping:
            return step_response

        # Projection par clé simple
        if isinstance(step_response, dict) and output_mapping in step_response:
            return step_response[output_mapping]

        return step_response

    def json_to_xml(self, json_data: dict[str, Any], root_tag: str = "request") -> str:
        """Convertit un dictionnaire JSON en document XML."""
        root = etree.Element(root_tag)

        def _build_xml(parent: etree.Element, data: Any):
            if isinstance(data, dict):
                for k, v in data.items():
                    child = etree.SubElement(parent, k)
                    _build_xml(child, v)
            elif isinstance(data, list):
                for item in data:
                    child = etree.SubElement(parent, "item")
                    _build_xml(child, item)
            else:
                parent.text = str(data) if data is not None else ""

        _build_xml(root, json_data)
        return etree.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")

    def xml_to_dict(self, xml_content: str) -> dict[str, Any]:
        """Convertit un document XML en dictionnaire JSON structuré."""
        root = etree.fromstring(xml_content.encode("utf-8"))

        def _parse_elem(elem: etree.Element) -> Any:
            children = list(elem)
            if not children:
                return elem.text
            d: dict[str, Any] = {}
            for child in children:
                tag = child.tag.split("}")[-1]  # Nettoyage namespace
                val = _parse_elem(child)
                if tag in d:
                    if isinstance(d[tag], list):
                        d[tag].append(val)
                    else:
                        d[tag] = [d[tag], val]
                else:
                    d[tag] = val
            return d

        return {root.tag.split("}")[-1]: _parse_elem(root)}


def get_transformation_service() -> TransformationService:
    return TransformationService()