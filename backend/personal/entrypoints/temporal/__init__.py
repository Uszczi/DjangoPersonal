"""Delivery of Domain events, orchestrated by Temporal (ADR 0002).

``workflows`` holds the deterministic workflow code, ``activities`` everything
that touches the outside world (the database, later the receivers), and
``worker`` the process that runs both (``just worker``). Like every entrypoint
it reaches core only through ``personal.wiring``.
"""
