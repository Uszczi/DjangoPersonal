"""Domain events: what happened to a user's data, for the outside world.

``contracts`` defines each event's payload and the envelope a receiver gets;
``log.record`` appends an event to the event log inside the use case's own unit
of work (the transactional outbox), so it commits exactly with the change.
"""
