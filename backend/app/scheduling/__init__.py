"""SIMPLIFIED DEMO CONSTRAINTS scheduling core; not Indian Railways rules.

Pure-data services derive train occupancy, candidate windows, and resource
availability. The CP-SAT solver is independently checked by the validator.
`data_loader` is the isolated database boundary; this phase adds no endpoints
or schedule persistence.
"""
