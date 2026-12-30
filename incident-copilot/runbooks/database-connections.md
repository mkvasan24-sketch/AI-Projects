# Payments fail with PoolTimeout

**Signs:** PoolTimeout errors, all pool connections in use, latency near the timeout.

**Likely cause:** code takes database connections and does not return them, often
after a recent deployment.

**Fix:** if it started after a deployment, roll that deployment back. Otherwise
escalate to the database owner.
