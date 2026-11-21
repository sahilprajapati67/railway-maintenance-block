"""
Connector adapter interfaces and simulated implementations.

D-06 (11_DECISIONS.md): one explicit adapter class per external system.
No single generic Protocol; each adapter has a named class.

The CONNECTOR_BACKEND env var selects the implementation set.
Only "simulated" is implemented in this prototype.
"""
