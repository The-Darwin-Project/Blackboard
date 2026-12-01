# BlackBoard/src/iam/__init__.py
# @ai-rules:
# 1. [Constraint]: Docstring-only package marker -- ZERO imports and ZERO runtime statements.
# 2. [Pattern]: Callers import explicit submodules (src.iam.models, src.iam.ports, src.iam.repository).
"""Hexagonal IAM domain, ports, PostgreSQL/InMemory repositories, cache, and authz policy."""
