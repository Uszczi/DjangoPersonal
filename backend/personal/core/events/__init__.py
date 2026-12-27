"""Domain events: what happened to a user's data, for the outside world.

``contracts`` defines each event's payload and the envelope a receiver gets;
``log.record`` appends an event to the event log inside the use case's own unit
of work, so it commits exactly with the change, and starts its delivery through
the ``ports.EventPublisher`` in the same step (ADR 0004).
"""
