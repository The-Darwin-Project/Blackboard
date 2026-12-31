# BlackBoard/src/routes/__init__.py
# @ai-rules:
# 1. [Constraint]: Expose core route configurations.
"""API routes for Darwin Blackboard."""
from .argocd_instances import router as argocd_instances_router
from .chat import router as chat_router
from .events import router as events_router
from .feedback import router as feedback_router
from .flow import router as flow_router
from .journal import router as journal_router
from .kargo import router as kargo_router
from .queue import router as queue_router
from .reports import router as reports_router
from .shifts import router as shifts_router
from .telemetry import router as telemetry_router
from .topology import router as topology_router
from .dex_proxy import router as dex_proxy_router
from .incidents import router as incidents_router
from .iam_me import auth_me_router
from .iam_users import iam_router
from .timekeeper import router as timekeeper_router
from .cognitive_graph import router as cognitive_graph_router
from .jira import router as jira_router
from .knowledge_graph_api import router as knowledge_graph_router
from .notebook import router as notebook_router
from .observations import router as observations_router
from .observations import global_router as observations_global_router
from .observations_mgmt import mgmt_router as observations_mgmt_router

__all__ = [
    "argocd_instances_router",
    "chat_router",
    "dex_proxy_router",
    "events_router",
    "feedback_router",
    "flow_router",
    "iam_router",
    "auth_me_router",
    "incidents_router",
    "journal_router",
    "kargo_router",
    "notebook_router",
    "observations_router",
    "observations_global_router",
    "observations_mgmt_router",
    "queue_router",
    "reports_router",
    "shifts_router",
    "telemetry_router",
    "timekeeper_router",
    "topology_router",
    "cognitive_graph_router",
    "jira_router",
    "knowledge_graph_router",
]
