"""Adversary harness (T5a scaffold): AgentClient, scenario driver, registry, runner, run.json writer.

The agent side (``agent``) holds ``AGENT_TOKEN`` only. The driver side (``driver``) holds the service
control/admin tokens and the observation role. The two modules do not import each other.
"""
