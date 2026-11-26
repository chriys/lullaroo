"""Specialised production agents.

Each module exposes a single ``run`` coroutine.  Agents receive an
:class:`~agents.base.AgentContext` (settings + LLM gateway) and domain-specific
inputs, and return validated Pydantic models or plain script text.  They never
touch graph state, disks or ffmpeg directly — the graph nodes own orchestration
and side effects.
"""
