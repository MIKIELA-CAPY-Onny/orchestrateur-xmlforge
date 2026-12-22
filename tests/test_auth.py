"""
tests/test_auth.py
==================
Tests de sécurité, authentification, hachage, signatures HMAC et permissions RBAC.
"""

import unittest

from app.core.permissions import Permission, Role, permissions_for_role, role_has_permission
from app.core.security import (
    extract_session_token,
    hash_password,
    is_valid_email,
    sign_session_token,
    validate_password_policy,
    verify_password,
)
from tests.conftest import get_test_client


class TestAuthSecurity(unittest.TestCase):
    """Tests unitaires des fonctions de sécurité et de cryptographie."""

    def test_password_policy_validation(self):
        """Vérifie le respect des règles de complexité des mots de passe."""
        # Trop court (< 8 caractères)
        valid, msg = validate_password_policy("Ab1!")
        self.assertFalse(valid)

        # Uniquement des lettres
        valid, msg = validate_password_policy("MotDePasseSansChiffre")
        self.assertFalse(valid)

        # Uniquement des chiffres
        valid, msg = validate_password_policy("1234567890")
        self.assertFalse(valid)

        # Valide (lettres + chiffres >= 8)
        valid, msg = validate_password_policy("Admin1234!")
        self.assertTrue(valid)

    def test_bcrypt_hash_and_verification(self):
        """Vérifie le hachage et la vérification des mots de passe avec bcrypt."""
        password = "SecurePassword2026!"
        pw_hash = hash_password(password)

        self.assertTrue(pw_hash.startswith("$2b$") or pw_hash.startswith("$2a$"))
        self.assertTrue(verify_password(password, pw_hash))
        self.assertFalse(verify_password("WrongPassword!", pw_hash))

    def test_hmac_session_token_signing(self):
        """Vérifie la signature et la détection d'altération des jetons de session."""
        raw_token = "session-token-xyz-123456789"
        signed = sign_session_token(raw_token)

        self.assertIn(".", signed)
        extracted = extract_session_token(signed)
        self.assertEqual(extracted, raw_token)

        # Tentative d'altération
        tampered = signed[:-1] + ("a" if signed[-1] != "a" else "b")
        self.assertIsNone(extract_session_token(tampered))

    def test_email_validator(self):
        """Vérifie la validation des adresses email."""
        self.assertTrue(is_valid_email("admin@orchestrateur.local"))
        self.assertTrue(is_valid_email("user.demo@company.com"))
        self.assertFalse(is_valid_email("not-an-email"))
        self.assertFalse(is_valid_email("@domain.com"))

    def test_rbac_permissions(self):
        """Vérifie la matrice de permissions par rôle RBAC."""
        # ADMIN dispose de toutes les permissions
        self.assertTrue(role_has_permission(Role.ADMIN, Permission.USERS_WRITE))
        self.assertTrue(role_has_permission(Role.ADMIN, Permission.SERVICES_WRITE))

        # SUPERVISOR est en lecture seule
        self.assertTrue(role_has_permission(Role.SUPERVISOR, Permission.MONITORING_READ))
        self.assertFalse(role_has_permission(Role.SUPERVISOR, Permission.USERS_WRITE))

        # CONSUMER ne peut pas administrer les utilisateurs
        self.assertTrue(role_has_permission(Role.CONSUMER, Permission.EXECUTIONS_SUBMIT))
        self.assertFalse(role_has_permission(Role.CONSUMER, Permission.USERS_WRITE))


class TestAuthEndpoints(unittest.TestCase):
    """Tests des points de terminaison HTTP de l'authentification."""

    def setUp(self):
        self.client = get_test_client()

    def test_login_invalid_credentials(self):
        """Vérifie le rejet d'identifiants incorrects sur /api/v1/auth/login."""
        response = self.client.post(
            "/api/v1/auth/login",
            json={"username_or_email": "unknown_user", "password": "WrongPassword123!"},
        )
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()