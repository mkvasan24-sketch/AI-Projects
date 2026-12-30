# Payments fail with ProviderConnectionError

**Signs:** ProviderConnectionError, host cannot be resolved or connection refused.

**Likely cause:** a wrong provider address or credential in the configuration.

**Fix:** compare the latest configuration changes. If a deployment changed provider
settings, roll it back.
