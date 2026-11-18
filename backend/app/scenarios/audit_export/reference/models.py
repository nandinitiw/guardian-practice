from dataclasses import dataclass


@dataclass
class User:
    id: str
    email: str
    tenant_id: str
    role: str          # "viewer" | "auditor" | "admin"
    token: str         # session token, set by the auth middleware
