from __future__ import annotations

import logging
import re
import threading
from pathlib import Path
from typing import Any

from lxml import etree

from app.core.config import BASE_DIR, get_settings
from app.core.exceptions import NotFoundError, ValidationError

NAMESPACES = {
    "wsdl": "http://schemas.xmlsoap.org/wsdl/",
    "soap": "http://schemas.xmlsoap.org/wsdl/soap/",
    "xsd": "http://www.w3.org/2001/XMLSchema",
    "tns": "http://orchestrateur.local/pay",
    "xsi": "http://www.w3.org/2001/XMLSchema-instance",
}

_COMMENT_RE = re.compile(r"\(\:.*?\:\)", re.DOTALL)
_DECLARE_RE = re.compile(r"declare\s+variable\s+\$(\w+)\s+external\s*;", re.IGNORECASE)
_FOR_WITH_WHERE_RE = re.compile(
    r"for\s+\$(\w+)\s+in\s+(.+?)\s+where\s+(.+?)\s+return\s+(.+)",
    re.IGNORECASE | re.DOTALL,
)
_FOR_WITHOUT_WHERE_RE = re.compile(
    r"for\s+\$(\w+)\s+in\s+(.+?)\s+return\s+(.+)", re.IGNORECASE | re.DOTALL
)
_COLLECTION_RE = re.compile(r"collection\(\s*['\"]([^'\"]+)['\"]\s*\)\s*(.*)", re.IGNORECASE | re.DOTALL)
_DOC_RE = re.compile(r"doc\(\s*(.+?)\s*\)\s*(.*)", re.IGNORECASE | re.DOTALL)
_AND_SPLIT_RE = re.compile(r"\s+and\s+", re.IGNORECASE)
_PREDICATE_RE = re.compile(
    r"\$(\w+)\s*/\s*(@?[\w:\-\.]+)\s*=\s*(\$(\w+)|'([^']*)'|\"([^\"]*)\")",
    re.IGNORECASE,
)
_RETURN_RE = re.compile(r"^\$(\w+)\s*(.*)$", re.DOTALL)
_COLLECTION_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_FILENAME_RE = re.compile(r"^[A-Za-z0-9_\-]+\.(xml|wsdl)$")

logger = logging.getLogger("app.db.xml_manager")


def _local_name(tag: str) -> str:
    if tag.startswith("{"):
        return tag.split("}", 1)[1]
    return tag


class XmlManager:
    def __init__(
        self,
        collections_dir: str | Path | None = None,
        xquery_dir: str | Path | None = None,
        strict_validation: bool | None = None,
    ) -> None:
        settings = get_settings()
        base_col = Path(collections_dir) if collections_dir else Path(settings.XML_COLLECTIONS_DIR)
        base_xq = Path(xquery_dir) if xquery_dir else Path(settings.XQUERY_SCRIPTS_DIR)
        if not base_col.is_absolute():
            base_col = BASE_DIR / base_col
        if not base_xq.is_absolute():
            base_xq = BASE_DIR / base_xq
        self.collections_dir = base_col.resolve()
        self.xquery_dir = base_xq.resolve()
        self.strict = settings.XML_STRICT_VALIDATION if strict_validation is None else strict_validation
        self._lock = threading.RLock()
        self._virtual: dict[str, list[etree._Element]] = {}
        self._parser_strict = etree.XMLParser(recover=False, resolve_entities=False, no_network=True)
        self._parser_lenient = etree.XMLParser(recover=True, resolve_entities=False, no_network=True)
        self.ensure_dirs()

    def ensure_dirs(self) -> None:
        self.collections_dir.mkdir(parents=True, exist_ok=True)
        self.xquery_dir.mkdir(parents=True, exist_ok=True)

    def _check_collection(self, collection: str) -> str:
        name = (collection or "").strip()
        if not _COLLECTION_NAME_RE.match(name):
            raise ValidationError(f"Collection XML invalide : {collection}")
        return name

    def _check_filename(self, filename: str) -> str:
        name = (filename or "").strip()
        if not _FILENAME_RE.match(name):
            raise ValidationError(f"Nom de document XML invalide : {filename}")
        return name

    def _resolve_logical_path(self, logical_path: str) -> Path:
        text = (logical_path or "").strip().replace("\\", "/").lstrip("/")
        if not text or ".." in text.split("/"):
            raise ValidationError(f"Chemin XML invalide : {logical_path}")
        target = (self.collections_dir / text).resolve()
        try:
            target.relative_to(self.collections_dir)
        except ValueError as exc:
            raise ValidationError(f"Chemin XML hors collections : {logical_path}") from exc
        return target

    def parse_xml(self, content: str | bytes, strict: bool | None = None) -> etree._Element:
        data = content.encode("utf-8") if isinstance(content, str) else content
        use_strict = self.strict if strict is None else strict
        try:
            return etree.fromstring(data, parser=self._parser_strict)
        except etree.XMLSyntaxError as exc:
            if use_strict:
                raise ValidationError(f"Document XML invalide : {exc}") from exc
            try:
                return etree.fromstring(data, parser=self._parser_lenient)
            except etree.XMLSyntaxError as exc2:
                raise ValidationError(f"Document XML invalide : {exc2}") from exc2

    def validate_xml(self, content: str | bytes) -> bool:
        try:
            self.parse_xml(content)
            return True
        except ValidationError:
            if self.strict:
                raise
            return False

    def list_collections(self) -> list[str]:
        with self._lock:
            names = [p.name for p in self.collections_dir.iterdir() if p.is_dir()]
            for virtual in self._virtual:
                if virtual not in names:
                    names.append(virtual)
            return sorted(names)

    def list_documents(self, collection: str) -> list[str]:
        name = self._check_collection(collection)
        with self._lock:
            files: list[str] = []
            folder = self.collections_dir / name
            if folder.is_dir():
                for path in sorted(folder.iterdir()):
                    if path.is_file() and path.suffix in (".xml", ".wsdl"):
                        files.append(path.name)
            if name in self._virtual and not files:
                files.append("virtual.xml")
            return files

    def read_document_text(self, logical_path: str) -> str:
        target = self._resolve_logical_path(logical_path)
        if not target.is_file():
            raise NotFoundError(f"Document XML introuvable : {logical_path}")
        return target.read_text(encoding="utf-8")

    def parse_document(self, logical_path: str) -> etree._Element:
        # Collections virtuelles : la racine du document memorise est exposee
        # quel que soit le nom de fichier demande (ex. "wsdl/virtual.wsdl").
        text = (logical_path or "").strip().replace("\\", "/").lstrip("/")
        parts = text.split("/", 1)
        if len(parts) == 2 and parts[0] in self._virtual:
            roots = self._virtual[parts[0]]
            if roots:
                return roots[0]
        return self.parse_xml(self.read_document_text(logical_path))

    def write_document(self, collection: str, filename: str, content: str | bytes | etree._Element) -> Path:
        name = self._check_collection(collection)
        fname = self._check_filename(filename)
        if isinstance(content, etree._Element):
            text = etree.tostring(content, encoding="unicode", xml_declaration=False)
        elif isinstance(content, bytes):
            text = content.decode("utf-8")
        else:
            text = content
        root = self.parse_xml(text)
        canonical = etree.tostring(root, encoding="unicode", pretty_print=True, xml_declaration=False)
        with self._lock:
            folder = self.collections_dir / name
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / fname
            target.write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + canonical, encoding="utf-8")
            return target

    def delete_document(self, collection: str, filename: str) -> bool:
        name = self._check_collection(collection)
        fname = self._check_filename(filename)
        target = self.collections_dir / name / fname
        with self._lock:
            if not target.is_file():
                return False
            target.unlink()
            return True

    def load_collection_roots(self, collection: str) -> list[etree._Element]:
        name = self._check_collection(collection)
        with self._lock:
            if name in self._virtual:
                return list(self._virtual[name])
            folder = self.collections_dir / name
            if not folder.is_dir():
                return []
            roots: list[etree._Element] = []
            for path in sorted(folder.iterdir()):
                if path.is_file() and path.suffix in (".xml", ".wsdl"):
                    try:
                        roots.append(etree.fromstring(path.read_bytes(), parser=self._parser_strict))
                    except etree.XMLSyntaxError as exc:
                        if self.strict:
                            raise ValidationError(f"Document invalide {path.name} : {exc}") from exc
                        logger.warning("Document XML ignore", extra={"document": path.name})
            return roots

    def set_virtual_collection(self, name: str, content: str | bytes | etree._Element | list) -> None:
        key = self._check_collection(name)
        with self._lock:
            if isinstance(content, list):
                if not content:
                    self._virtual[key] = []
                    return
                if all(isinstance(e, etree._Element) and _local_name(e.tag) != key for e in content):
                    first_tag = _local_name(content[0].tag)
                    if first_tag not in ("services", "flows", "executions"):
                        wrapper = etree.Element(key if key in ("services", "flows", "executions") else "items")
                        for item in content:
                            if isinstance(item, etree._Element):
                                wrapper.append(item)
                        self._virtual[key] = [wrapper]
                        return
                self._virtual[key] = [e for e in content if isinstance(e, etree._Element)]
                return
            if isinstance(content, etree._Element):
                self._virtual[key] = [content]
                return
            self._virtual[key] = [self.parse_xml(content)]

    def clear_virtual_collection(self, name: str) -> None:
        key = self._check_collection(name)
        with self._lock:
            self._virtual.pop(key, None)

    def _load_xquery_script(self, script_name: str) -> str:
        safe = (script_name or "").strip().replace("\\", "/").lstrip("/")
        if not safe.endswith(".xq") or ".." in safe.split("/") or "/" in safe:
            raise ValidationError(f"Script XQuery invalide : {script_name}")
        target = (self.xquery_dir / safe).resolve()
        try:
            target.relative_to(self.xquery_dir)
        except ValueError as exc:
            raise ValidationError(f"Script XQuery hors dossier : {script_name}") from exc
        if not target.is_file():
            raise NotFoundError(f"Script XQuery introuvable : {script_name}")
        return target.read_text(encoding="utf-8")

    def _parse_xquery(self, script_text: str) -> dict[str, Any]:
        without_comments = _COMMENT_RE.sub(" ", script_text)
        variables = _DECLARE_RE.findall(without_comments)
        match = _FOR_WITH_WHERE_RE.search(without_comments)
        if match:
            return {
                "variables": variables,
                "for_var": match.group(1),
                "source": match.group(2).strip(),
                "where": match.group(3).strip(),
                "return": match.group(4).strip().rstrip(";").strip(),
            }
        match2 = _FOR_WITHOUT_WHERE_RE.search(without_comments)
        if match2:
            return {
                "variables": variables,
                "for_var": match2.group(1),
                "source": match2.group(2).strip(),
                "where": "",
                "return": match2.group(3).strip().rstrip(";").strip(),
            }
        raise ValidationError("Script XQuery sans clause for valide")

    def _strip_root_prefix(self, root: etree._Element, suffix: str) -> str:
        text = (suffix or "").strip()
        if not text or not text.startswith("/"):
            return text
        parts = text.lstrip("/").split("/", 1)
        first_local = parts[0].split(":")[-1]
        if first_local == _local_name(root.tag):
            if len(parts) == 1:
                return ""
            return "/" + parts[1]
        return text

    def _apply_suffix(self, root: etree._Element, suffix: str) -> list[etree._Element]:
        text = (suffix or "").strip()
        if not text:
            return [root]
        text = self._strip_root_prefix(root, text)
        if not text:
            return [root]
        xpath_expr = text if text.startswith(".") else ("." + text if text.startswith("/") else "./" + text)
        try:
            results = root.xpath(xpath_expr, namespaces=NAMESPACES)
        except etree.XPathEvalError as exc:
            raise ValidationError(f"Expression XPath invalide : {suffix}") from exc
        return [r for r in results if isinstance(r, etree._Element)]

    def _eval_source(self, source_expr: str, params: dict[str, Any]) -> list[etree._Element]:
        text = (source_expr or "").strip()
        col_match = _COLLECTION_RE.match(text)
        if col_match:
            collection = col_match.group(1).strip()
            suffix = (col_match.group(2) or "").strip()
            candidates: list[etree._Element] = []
            for root in self.load_collection_roots(collection):
                candidates.extend(self._apply_suffix(root, suffix))
            return candidates
        doc_match = _DOC_RE.match(text)
        if doc_match:
            inside = (doc_match.group(1) or "").strip()
            suffix = (doc_match.group(2) or "").strip()
            doc_path = ""
            if inside.startswith("$"):
                doc_path = str(params.get(inside.lstrip("$"), "") or "")
                if not doc_path:
                    return []
            elif (inside.startswith("'") and inside.endswith("'")) or (
                inside.startswith('"') and inside.endswith('"')
            ):
                doc_path = inside[1:-1]
            else:
                doc_path = inside
            if not doc_path:
                return []
            try:
                root = self.parse_document(doc_path)
            except NotFoundError:
                return []
            return self._apply_suffix(root, suffix)
        raise ValidationError(f"Source XQuery non supportee : {source_expr}")

    def _element_value(self, element: etree._Element, path: str) -> str:
        text = (path or "").strip()
        if text.startswith("@"):
            attr = text[1:]
            if ":" in attr:
                prefix, local = attr.split(":", 1)
                uri = NAMESPACES.get(prefix)
                if uri:
                    return element.get("{" + uri + "}" + local) or ""
                return element.get(attr) or ""
            return element.get(attr) or ""
        try:
            child = element.find(text, namespaces=NAMESPACES)
        except etree.XPathEvalError:
            return ""
        if child is None or child.text is None:
            return ""
        return child.text.strip()

    def _eval_where(
        self, candidates: list[etree._Element], where_expr: str, for_var: str, params: dict[str, Any]
    ) -> list[etree._Element]:
        text = (where_expr or "").strip()
        if not text:
            return candidates
        filtered = list(candidates)
        for raw_predicate in _AND_SPLIT_RE.split(text):
            predicate = raw_predicate.strip().strip("() ").strip()
            if not predicate:
                continue
            match = _PREDICATE_RE.match(predicate)
            if not match:
                raise ValidationError(f"Predicat XQuery non supporte : {predicate}")
            left_var = match.group(1)
            left_path = match.group(2)
            param_name = match.group(4)
            literal = match.group(5) if match.group(5) is not None else match.group(6)
            if left_var != for_var:
                raise ValidationError(f"Variable inattendue dans where : {left_var}")
            if param_name is not None:
                value = params.get(param_name)
                if value is None or (isinstance(value, str) and value == ""):
                    continue
                expected = str(value)
            else:
                expected = str(literal or "")
            filtered = [e for e in filtered if self._element_value(e, left_path) == expected]
            if not filtered:
                break
        return filtered

    def _eval_return(
        self, filtered: list[etree._Element], return_expr: str, for_var: str
    ) -> list[Any]:
        text = (return_expr or "").strip()
        match = _RETURN_RE.match(text)
        if not match:
            raise ValidationError(f"Clause return non supportee : {return_expr}")
        var_name = match.group(1)
        suffix = (match.group(2) or "").strip()
        if var_name != for_var:
            raise ValidationError(f"Variable de retour inattendue : {var_name}")
        if not suffix:
            return list(filtered)
        results: list[Any] = []
        xpath_expr = suffix if suffix.startswith(".") else ("." + suffix if suffix.startswith("/") else "./" + suffix)
        for element in filtered:
            try:
                found = element.xpath(xpath_expr, namespaces=NAMESPACES)
            except etree.XPathEvalError as exc:
                raise ValidationError(f"Expression return invalide : {suffix}") from exc
            if isinstance(found, list):
                results.extend(found)
            else:
                results.append(found)
        return results

    def execute_xquery(self, script_name: str, params: dict[str, Any] | None = None) -> list[Any]:
        effective = dict(params or {})
        script = self._load_xquery_script(script_name)
        parsed = self._parse_xquery(script)
        candidates = self._eval_source(parsed["source"], effective)
        filtered = self._eval_where(candidates, parsed["where"], parsed["for_var"], effective)
        return self._eval_return(filtered, parsed["return"], parsed["for_var"])

    def find_service_by_name(self, name: str) -> list[etree._Element]:
        results = self.execute_xquery("find_service_by_name.xq", {"name": name})
        return [r for r in results if isinstance(r, etree._Element)]

    def get_wsdl_operations(self, document: str, operation_name: str | None = None) -> list[etree._Element]:
        results = self.execute_xquery(
            "get_wsdl_operations.xq", {"document": document, "operationName": operation_name or ""}
        )
        return [r for r in results if isinstance(r, etree._Element)]

    def search_execution_traces(
        self, status: str | None = None, service: str | None = None
    ) -> list[etree._Element]:
        results = self.execute_xquery(
            "search_execution_traces.xq", {"status": status or "", "service": service or ""}
        )
        return [r for r in results if isinstance(r, etree._Element)]

    def serialize_results(self, results: list[Any]) -> str:
        parts: list[str] = []
        for item in results:
            if isinstance(item, etree._Element):
                parts.append(etree.tostring(item, encoding="unicode", pretty_print=True).strip())
            else:
                parts.append(str(item))
        return "\n".join(p for p in parts if p)

    def service_element_to_dict(self, element: etree._Element) -> dict[str, Any]:
        provider = element.find("provider")
        instances = [
            {
                "name": node.get("name"),
                "host": node.get("host"),
                "port": node.get("port"),
                "protocol": node.get("protocol"),
                "status": node.get("status"),
                "weight": node.get("weight"),
                "active": node.get("active"),
            }
            for node in element.findall("instances/instance")
        ]
        endpoints = [
            {"path": node.get("path"), "method": node.get("method"), "description": node.get("description")}
            for node in element.findall("endpoints/endpoint")
        ]
        lb = element.find("policies/loadBalancing")
        retry = element.find("policies/retry")
        wsdl = element.find("wsdl")
        return {
            "name": element.get("name"),
            "version": element.get("version"),
            "protocol": element.get("protocol"),
            "status": element.get("status"),
            "category": element.get("category"),
            "description": (element.findtext("description") or "").strip(),
            "base_url": (element.findtext("baseUrl") or "").strip(),
            "provider": {
                "company": provider.get("company") if provider is not None else "",
                "contact": provider.get("contact") if provider is not None else "",
            },
            "instances": instances,
            "endpoints": endpoints,
            "wsdl": {
                "document": wsdl.get("document") if wsdl is not None else "",
                "version": wsdl.get("version") if wsdl is not None else "",
            },
            "load_balancing": {
                "type": lb.get("type") if lb is not None else "",
                "active": lb.get("active") if lb is not None else "",
            },
            "retry": {
                "max_attempts": retry.get("maxAttempts") if retry is not None else "",
                "delay_ms": retry.get("delayMs") if retry is not None else "",
                "backoff_factor": retry.get("backoffFactor") if retry is not None else "",
            },
        }

    def wsdl_operation_element_to_dict(self, element: etree._Element) -> dict[str, Any]:
        input_node = element.find("wsdl:input", namespaces=NAMESPACES)
        output_node = element.find("wsdl:output", namespaces=NAMESPACES)
        return {
            "operation_name": element.get("name") or "",
            "input_message": input_node.get("message") if input_node is not None else "",
            "output_message": output_node.get("message") if output_node is not None else "",
        }

    def execution_element_to_dict(self, element: etree._Element) -> dict[str, Any]:
        return {
            "id": element.get("id"),
            "request_id": element.get("requestId"),
            "step": element.get("step"),
            "service": element.get("service"),
            "instance": element.get("instance"),
            "status": element.get("status"),
            "attempt": element.get("attempt"),
            "duration_ms": element.get("durationMs"),
            "started_at": element.get("startedAt"),
            "finished_at": element.get("finishedAt"),
        }


_manager_lock = threading.Lock()
_manager_instance: XmlManager | None = None


def get_xml_manager() -> XmlManager:
    global _manager_instance
    if _manager_instance is None:
        with _manager_lock:
            if _manager_instance is None:
                _manager_instance = XmlManager()
    return _manager_instance


def reset_xml_manager() -> None:
    global _manager_instance
    with _manager_lock:
        _manager_instance = None