"""Educational protection model: users, roles (RBAC), access-control matrix.

This is a SIMULATION.  It does not enforce or read real Windows security."""
from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from core.process_model import ValidationError

PERMISSIONS = ("read", "write", "execute")
DISCLAIMER = ("Educational simulation only - these users, roles and permissions exist inside ProcessX "
              "and do not control real Windows accounts or files.")
DEFAULT_ROLES = {
    "admin": {"read", "write", "execute"},
    "developer": {"read", "write", "execute"},
    "editor": {"read", "write"},
    "viewer": {"read"},
}
ITERATIONS = 120_000


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt, digest = stored.split("$")
        test = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iters))
        return hmac.compare_digest(test.hex(), digest)
    except Exception:
        return False


@dataclass
class AccessDecision:
    granted: bool
    user: str
    role: str
    resource: str
    permission: str
    reason: str


class SecurityManager:
    def __init__(self):
        self.roles: Dict[str, Set[str]] = {k: set(v) for k, v in DEFAULT_ROLES.items()}
        self.users: Dict[str, dict] = {}                    # name -> {hash, role}
        self.acl: Dict[str, Dict[str, Set[str]]] = {}       # resource -> user -> explicit perms
        self.owners: Dict[str, str] = {}

    # ---- users / roles ------------------------------------------------------
    def add_user(self, name: str, password: str, role: str = "viewer") -> None:
        name = name.strip()
        if not name:
            raise ValidationError("Username cannot be empty.")
        if name in self.users:
            raise ValidationError(f"User '{name}' already exists.")
        if len(password) < 6:
            raise ValidationError("Demo passwords need at least 6 characters.")
        if role not in self.roles:
            raise ValidationError(f"Unknown role '{role}'.")
        self.users[name] = {"hash": hash_password(password), "role": role}

    def load_user(self, name: str, pw_hash: str, role: str) -> None:
        self.users[name] = {"hash": pw_hash, "role": role}

    def remove_user(self, name: str) -> None:
        self.users.pop(name, None)
        for acl in self.acl.values():
            acl.pop(name, None)

    def set_role(self, user: str, role: str) -> None:
        if user not in self.users or role not in self.roles:
            raise ValidationError("Unknown user or role.")
        self.users[user]["role"] = role

    def add_role(self, role: str, perms: Set[str]) -> None:
        if not role.strip() or not perms <= set(PERMISSIONS):
            raise ValidationError("Role needs a name and read/write/execute permissions only.")
        self.roles[role] = set(perms)

    def authenticate(self, name: str, password: str) -> bool:
        u = self.users.get(name)
        return bool(u) and verify_password(password, u["hash"])

    # ---- resources ----------------------------------------------------------
    def add_resource(self, resource: str, owner: str) -> None:
        self.owners[resource] = owner
        self.acl.setdefault(resource, {})

    def set_permissions(self, resource: str, user: str, perms: Set[str]) -> None:
        if resource not in self.acl or user not in self.users or not perms <= set(PERMISSIONS):
            raise ValidationError("Unknown resource/user or invalid permission.")
        self.acl[resource][user] = set(perms)

    def matrix(self) -> Dict[str, Dict[str, str]]:
        """Access control matrix rows=users, columns=resources, cells like 'rw-'."""
        out = {}
        for u, info in self.users.items():
            out[u] = {}
            for r in self.acl:
                perms = self._effective(u, r)
                out[u][r] = "".join(c if p in perms else "-" for c, p in zip("rwx", PERMISSIONS))
        return out

    def _effective(self, user: str, resource: str) -> Set[str]:
        explicit = self.acl.get(resource, {}).get(user)
        if explicit is not None:
            return set(explicit)                    # explicit ACL entry overrides the role
        if self.owners.get(resource) == user:
            return set(PERMISSIONS)
        return set()

    # ---- access check -------------------------------------------------------
    def check_access(self, user: str, resource: str, permission: str) -> AccessDecision:
        if permission not in PERMISSIONS:
            raise ValidationError("Permission must be read, write or execute.")
        info = self.users.get(user)
        if info is None:
            return AccessDecision(False, user, "-", resource, permission, "Unknown user.")
        if resource not in self.acl:
            return AccessDecision(False, user, info["role"], resource, permission, "Unknown resource.")
        role = info["role"]
        role_ok = permission in self.roles.get(role, set())
        acl = self._effective(user, resource)
        if not role_ok:
            return AccessDecision(False, user, role, resource, permission,
                                  f"Role '{role}' does not include the {permission} permission (RBAC).")
        if permission not in acl:
            return AccessDecision(False, user, role, resource, permission,
                                  f"Role allows {permission}, but {user} has no {permission} entry on this resource (ACL).")
        return AccessDecision(True, user, role, resource, permission,
                              f"Role '{role}' allows {permission} and the ACL grants it.")
