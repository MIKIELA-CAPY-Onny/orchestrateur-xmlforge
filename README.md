# Orchestrateur XMLForge

Orchestrateur de microservices SOAP et REST adossé à XMLForge via TCP/IP sur le port 3307.
L'application fournit un catalogue de services, un moteur d'orchestration séquentiel et parallèle,
le routage, l'équilibrage de charge, les reprises avec backoff, l'agrégation des réponses,
la supervision et une interface web par rôle.

## Architecture

    Navigateur / Client API
            |
            v
    FastAPI (app/main.py)
      |-- app/web : pages HTML Jinja2 par rôle (admin, provider, consumer)
      |-- app/api/v1 : API REST versionnée /api/v1
      |-- app/services : orchestrateur, routage, load balancing, retry, agrégation, santé
      |-- app/adapters : REST (JSON) et SOAP (XML) via fabrique de protocole
      |-- app/db : client TCP XMLForge port 3307 + repositories + gestionnaire XML/XQuery
      |-- app/core : configuration, sécurité, RBAC, exceptions, logs
            |
            |-- TCP 3307 --> XMLForge, base Orchestrateur (SQL relationnel)
            |-- HTTP ------> ms-users:8081, ms-catalog:8082, ms-pay:8083
            |-- Fichiers --> xml/collections et xml/xquery

Base relationnelle : roles, users, providers, consumers, service_categories, microservices,
service_instances, service_endpoints, wsdl_descriptions, wsdl_operations,
service_configurations, load_balancing_policies, retry_policies, routing_rules,
orchestration_flows, flow_steps, consumer_requests, request_executions,
execution_logs, error_logs, health_checks, monitoring_events, audit_logs,
api_credentials, session_tokens.

## Prérequis

- Python 3.11 ou supérieur
- XMLForge démarré, serveur TCP à l'écoute sur 127.0.0.1:3307
- Un identifiant TCP XMLForge valide créé dans les paramètres XMLForge
- Base XMLForge nommée Orchestrateur
- Docker et Docker Compose en option pour les microservices mockés

## Installation locale

1. Cloner ou créer le dossier du projet puis entrer dedans.
2. Créer l'environnement virtuel et l'activer.
3. Installer les dépendances.
4. Copier la configuration d'exemple et renseigner les secrets.

```bash
python -m venv .venv
.venv/Scripts/activate
pip install -r requirements.txt
copy .env.example .env