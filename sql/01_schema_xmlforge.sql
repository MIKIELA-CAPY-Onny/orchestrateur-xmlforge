CREATE TABLE roles (
    id INT PRIMARY KEY AUTO_INCREMENT,
    name VARCHAR(50) NOT NULL UNIQUE,
    description VARCHAR(255)
);
CREATE TABLE users (
    id INT PRIMARY KEY AUTO_INCREMENT,
    email VARCHAR(150) NOT NULL UNIQUE,
    full_name VARCHAR(150) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role_id INT REFERENCES roles(id) ON DELETE RESTRICT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP
);
CREATE TABLE providers (
    id INT PRIMARY KEY AUTO_INCREMENT,
    user_id INT REFERENCES users(id) ON DELETE CASCADE,
    company_name VARCHAR(150) NOT NULL,
    contact_email VARCHAR(150),
    phone VARCHAR(30),
    description VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE consumers (
    id INT PRIMARY KEY AUTO_INCREMENT,
    user_id INT REFERENCES users(id) ON DELETE CASCADE,
    application_name VARCHAR(150) NOT NULL,
    description VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE service_categories (
    id INT PRIMARY KEY AUTO_INCREMENT,
    name VARCHAR(100) NOT NULL UNIQUE,
    description VARCHAR(500)
);
CREATE TABLE microservices (
    id INT PRIMARY KEY AUTO_INCREMENT,
    provider_id INT REFERENCES providers(id) ON DELETE CASCADE,
    category_id INT REFERENCES service_categories(id) ON DELETE SET NULL,
    name VARCHAR(150) NOT NULL,
    version VARCHAR(30) DEFAULT '1.0.0',
    description VARCHAR(500),
    protocol VARCHAR(20) NOT NULL,
    base_url VARCHAR(255),
    status VARCHAR(30) DEFAULT 'ACTIVE',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE service_instances (
    id INT PRIMARY KEY AUTO_INCREMENT,
    microservice_id INT REFERENCES microservices(id) ON DELETE CASCADE,
    instance_name VARCHAR(150) NOT NULL,
    host VARCHAR(150) NOT NULL,
    port INT NOT NULL,
    protocol VARCHAR(20) DEFAULT 'HTTP',
    status VARCHAR(30) DEFAULT 'UP',
    weight INT DEFAULT 1,
    is_active BOOLEAN DEFAULT TRUE,
    last_heartbeat TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE service_endpoints (
    id INT PRIMARY KEY AUTO_INCREMENT,
    microservice_id INT REFERENCES microservices(id) ON DELETE CASCADE,
    path VARCHAR(255) NOT NULL,
    http_method VARCHAR(10) DEFAULT 'GET',
    description VARCHAR(500)
);
CREATE TABLE wsdl_descriptions (
    id INT PRIMARY KEY AUTO_INCREMENT,
    microservice_id INT REFERENCES microservices(id) ON DELETE CASCADE,
    source_url VARCHAR(255),
    content CLOB,
    version VARCHAR(30) DEFAULT '1.0',
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE wsdl_operations (
    id INT PRIMARY KEY AUTO_INCREMENT,
    wsdl_id INT REFERENCES wsdl_descriptions(id) ON DELETE CASCADE,
    operation_name VARCHAR(150) NOT NULL,
    input_message VARCHAR(255),
    output_message VARCHAR(255),
    description VARCHAR(500)
);
CREATE TABLE service_configurations (
    id INT PRIMARY KEY AUTO_INCREMENT,
    microservice_id INT REFERENCES microservices(id) ON DELETE CASCADE,
    config_key VARCHAR(100) NOT NULL,
    config_value VARCHAR(500),
    description VARCHAR(255)
);
CREATE TABLE load_balancing_policies (
    id INT PRIMARY KEY AUTO_INCREMENT,
    microservice_id INT REFERENCES microservices(id) ON DELETE CASCADE,
    policy_type VARCHAR(50) NOT NULL,
    description VARCHAR(255),
    is_active BOOLEAN DEFAULT TRUE
);
CREATE TABLE retry_policies (
    id INT PRIMARY KEY AUTO_INCREMENT,
    microservice_id INT REFERENCES microservices(id) ON DELETE CASCADE,
    max_attempts INT DEFAULT 3,
    delay_ms INT DEFAULT 1000,
    backoff_factor FLOAT DEFAULT 1.5,
    is_active BOOLEAN DEFAULT TRUE
);
CREATE TABLE routing_rules (
    id INT PRIMARY KEY AUTO_INCREMENT,
    microservice_id INT REFERENCES microservices(id) ON DELETE CASCADE,
    rule_name VARCHAR(150) NOT NULL,
    condition_expr VARCHAR(500),
    target_instance_id INT REFERENCES service_instances(id) ON DELETE SET NULL,
    priority INT DEFAULT 1,
    is_active BOOLEAN DEFAULT TRUE
);
CREATE TABLE orchestration_flows (
    id INT PRIMARY KEY AUTO_INCREMENT,
    name VARCHAR(150) NOT NULL,
    description VARCHAR(500),
    protocol VARCHAR(20) DEFAULT 'REST',
    created_by INT REFERENCES users(id) ON DELETE SET NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE flow_steps (
    id INT PRIMARY KEY AUTO_INCREMENT,
    flow_id INT REFERENCES orchestration_flows(id) ON DELETE CASCADE,
    step_order INT NOT NULL,
    microservice_id INT REFERENCES microservices(id) ON DELETE RESTRICT,
    operation_name VARCHAR(150),
    execution_mode VARCHAR(20) DEFAULT 'SEQUENTIAL',
    depends_on_step_id INT REFERENCES flow_steps(id) ON DELETE SET NULL,
    timeout_ms INT DEFAULT 30000,
    is_active BOOLEAN DEFAULT TRUE
);
CREATE TABLE consumer_requests (
    id INT PRIMARY KEY AUTO_INCREMENT,
    consumer_id INT REFERENCES consumers(id) ON DELETE SET NULL,
    flow_id INT REFERENCES orchestration_flows(id) ON DELETE SET NULL,
    protocol VARCHAR(20) DEFAULT 'REST',
    request_payload CLOB,
    response_payload CLOB,
    http_status_code INT,
    status VARCHAR(30) DEFAULT 'PENDING',
    submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP
);
CREATE TABLE request_executions (
    id INT PRIMARY KEY AUTO_INCREMENT,
    request_id INT REFERENCES consumer_requests(id) ON DELETE CASCADE,
    step_id INT REFERENCES flow_steps(id) ON DELETE SET NULL,
    instance_id INT REFERENCES service_instances(id) ON DELETE SET NULL,
    status VARCHAR(30) DEFAULT 'PENDING',
    attempt_number INT DEFAULT 1,
    output_payload CLOB,
    error_message VARCHAR(500),
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMP,
    duration_ms INT
);
CREATE TABLE execution_logs (
    id INT PRIMARY KEY AUTO_INCREMENT,
    request_id INT REFERENCES consumer_requests(id) ON DELETE CASCADE,
    log_level VARCHAR(20) DEFAULT 'INFO',
    message VARCHAR(500),
    details CLOB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE error_logs (
    id INT PRIMARY KEY AUTO_INCREMENT,
    request_id INT REFERENCES consumer_requests(id) ON DELETE CASCADE,
    error_code VARCHAR(100),
    error_message VARCHAR(500),
    stack_trace CLOB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE health_checks (
    id INT PRIMARY KEY AUTO_INCREMENT,
    instance_id INT REFERENCES service_instances(id) ON DELETE CASCADE,
    status VARCHAR(30) DEFAULT 'UP',
    response_time_ms INT,
    message VARCHAR(255),
    checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE monitoring_events (
    id INT PRIMARY KEY AUTO_INCREMENT,
    microservice_id INT REFERENCES microservices(id) ON DELETE CASCADE,
    event_type VARCHAR(50) NOT NULL,
    severity VARCHAR(20) DEFAULT 'INFO',
    message VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE audit_logs (
    id INT PRIMARY KEY AUTO_INCREMENT,
    user_id INT REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    entity_type VARCHAR(50),
    entity_id INT,
    details CLOB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE api_credentials (
    id INT PRIMARY KEY AUTO_INCREMENT,
    consumer_id INT REFERENCES consumers(id) ON DELETE CASCADE,
    api_key VARCHAR(150) NOT NULL UNIQUE,
    secret_hash VARCHAR(255) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP
);
CREATE TABLE session_tokens (
    id INT PRIMARY KEY AUTO_INCREMENT,
    user_id INT REFERENCES users(id) ON DELETE CASCADE,
    token VARCHAR(255) NOT NULL UNIQUE,
    issued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE
);
CREATE INDEX idx_users_role ON users (role_id);
CREATE INDEX idx_providers_user ON providers (user_id);
CREATE INDEX idx_consumers_user ON consumers (user_id);
CREATE INDEX idx_microservices_provider ON microservices (provider_id);
CREATE INDEX idx_microservices_category ON microservices (category_id);
CREATE INDEX idx_microservices_status ON microservices (status);
CREATE INDEX idx_instances_microservice ON service_instances (microservice_id);
CREATE INDEX idx_instances_status ON service_instances (status);
CREATE INDEX idx_endpoints_microservice ON service_endpoints (microservice_id);
CREATE INDEX idx_wsdl_microservice ON wsdl_descriptions (microservice_id);
CREATE INDEX idx_wsdl_ops_wsdl ON wsdl_operations (wsdl_id);
CREATE INDEX idx_config_microservice ON service_configurations (microservice_id);
CREATE INDEX idx_lb_microservice ON load_balancing_policies (microservice_id);
CREATE INDEX idx_retry_microservice ON retry_policies (microservice_id);
CREATE INDEX idx_routing_microservice ON routing_rules (microservice_id);
CREATE INDEX idx_routing_target ON routing_rules (target_instance_id);
CREATE INDEX idx_flows_creator ON orchestration_flows (created_by);
CREATE INDEX idx_steps_flow ON flow_steps (flow_id);
CREATE INDEX idx_steps_microservice ON flow_steps (microservice_id);
CREATE INDEX idx_requests_consumer ON consumer_requests (consumer_id);
CREATE INDEX idx_requests_flow ON consumer_requests (flow_id);
CREATE INDEX idx_requests_status ON consumer_requests (status);
CREATE INDEX idx_executions_request ON request_executions (request_id);
CREATE INDEX idx_executions_step ON request_executions (step_id);
CREATE INDEX idx_executions_instance ON request_executions (instance_id);
CREATE INDEX idx_execlogs_request ON execution_logs (request_id);
CREATE INDEX idx_errorlogs_request ON error_logs (request_id);
CREATE INDEX idx_health_instance ON health_checks (instance_id);
CREATE INDEX idx_health_status ON health_checks (status);
CREATE INDEX idx_monitoring_microservice ON monitoring_events (microservice_id);
CREATE INDEX idx_monitoring_severity ON monitoring_events (severity);
CREATE INDEX idx_audit_user ON audit_logs (user_id);
CREATE INDEX idx_apicred_consumer ON api_credentials (consumer_id);
CREATE INDEX idx_sessions_user ON session_tokens (user_id);