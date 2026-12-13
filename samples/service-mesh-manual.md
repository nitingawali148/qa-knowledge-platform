# Service Mesh Operations Manual (Sample)

## Mutual TLS (mTLS)

To require mTLS for every workload in a namespace, apply a PeerAuthentication resource in that namespace with `spec.mtls.mode` set to `STRICT`. The resource must be named `default` to apply namespace-wide.

```yaml
apiVersion: security.mesh.io/v1
kind: PeerAuthentication
metadata:
  name: default
  namespace: payments
spec:
  mtls:
    mode: STRICT
```

During migration, set `spec.mtls.mode` to `PERMISSIVE` so workloads accept both plaintext and mTLS traffic. Switch to `STRICT` once every workload has a sidecar injected.

Verify the result with `meshctl check tls --namespace <namespace>`; each workload should report mode STRICT.

There is no environment variable or node-level config file for mTLS: mode is controlled only through PeerAuthentication resources.

## Retries

Add a `retries` block to the route in a VirtualService: `attempts` sets the maximum number of retries, `perTryTimeout` bounds each attempt, and `retryOn` lists the conditions (for example `5xx,reset,connect-failure`).

Retries multiply load on a struggling upstream; combine them with a circuit breaker (DestinationRule `outlierDetection`) to avoid retry storms.

## Timeouts

Set `timeout` on a VirtualService route to bound the total request time, including retries. The default is 15 seconds.

## Sidecar injection

Label a namespace with `mesh-injection=enabled` and restart its deployments to inject sidecars. Check injection with `meshctl check sidecars --namespace <namespace>`.
