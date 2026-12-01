"""Local workstation operator allow-list for offline dataset workflows.

This is not a replacement for application JWT/RBAC. The policy file must be
managed by department IT and protected by operating-system ACLs.
"""
from __future__ import annotations
import json,getpass
from pathlib import Path
from typing import Any

def _operators(policy_path: str|Path) -> list[dict[str,Any]]:
    path=Path(policy_path)
    if not path.is_file() or path.stat().st_size>1024*1024: raise PermissionError("controlled operator policy is unavailable")
    payload=json.loads(path.read_text(encoding="utf-8"))
    operators=payload.get("operators")
    if not isinstance(operators,list): raise ValueError("operator policy must contain an operators array")
    accounts=[str(row.get("os_account","")).casefold() for row in operators]
    if len(accounts)!=len(set(accounts)): raise ValueError("OS account entries must be unique")
    return operators

def resolve_current(policy_path: str|Path, *, allowed_roles: set[str],
                    organization: str|None=None) -> dict[str,Any]:
    account=getpass.getuser().casefold()
    operator=next((row for row in _operators(policy_path) if str(row.get("os_account","")).casefold()==account),None)
    if not operator or operator.get("active") is not True: raise PermissionError("current workstation account is not an active dataset operator")
    role=str(operator.get("role","")).upper()
    if role not in allowed_roles: raise PermissionError("operator role is not permitted for this dataset action")
    scope=operator.get("organizations",[])
    if role!="SUPER_ADMIN" and (not isinstance(scope,list) or (organization is not None and organization.casefold() not in {str(item).casefold() for item in scope})):
        raise PermissionError("operator is not authorized for this source organization")
    if not operator.get("actor_id"): raise ValueError("operator policy entry is missing actor_id")
    return {**operator,"role":role}

def resolve_assignee(policy_path: str|Path, *, actor_id: str, organization: str) -> dict[str,Any]:
    operator=next((row for row in _operators(policy_path) if row.get("actor_id")==actor_id and row.get("active") is True),None)
    if not operator: raise PermissionError("assigned annotator is not an active dataset operator")
    role=str(operator.get("role","")).upper()
    if role not in {"FIELD_WORKER","DEPARTMENT_ADMIN","SUPER_ADMIN"}: raise PermissionError("assigned role cannot annotate images")
    if role!="SUPER_ADMIN" and organization.casefold() not in {str(item).casefold() for item in operator.get("organizations",[])}: raise PermissionError("annotator is outside the source organization")
    return {**operator,"role":role}

