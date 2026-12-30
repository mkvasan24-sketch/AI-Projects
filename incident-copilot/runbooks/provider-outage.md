# Payments fail with ProviderUnavailable

**Signs:** ProviderUnavailable errors, HTTP 503 from the payment provider, slow requests.

**Likely cause:** the provider itself is down. Our deployments do not cause this.

**Fix:** escalate, check the provider status page and contact their support.
Rolling back will not help.
