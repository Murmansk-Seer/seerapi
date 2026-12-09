# Portrait endpoint candidate

This is an isolated, host-independent candidate, not a deployed endpoint. Run `python -m unittest -v` here (requires Pillow). The source hash is SHA-256 of decoded RGBA bytes, matching `seerapi/patches/portrait-corrections/build.py`; donor file bytes are checked independently. All responses currently use `no-store` as a conservative initial policy.

The adapter must receive the raw, unnormalized request path and query. A trusted authoritative catalog must distinguish absent IDs (`Absent`) from uncertainty/unavailability, and `original(display_id)` must read the raw source associated with that exact display ID. `donor_original(key)` must resolve only server-controlled registry keys and read raw original assets, never call this endpoint or apply mappings. Both methods must supply current provenance consistently. The rule registry must be complete and authoritative: a missing rule currently means an ordinary original, not a failed manifest load. Construct a resolver only after validated, atomic registry loading; reject duplicate IDs and malformed/incomplete evidence before startup. Loader/catalog synchronization, strict resource/PNG size limits, security controls, metrics and operational alerting remain production responsibilities.

`portrait_application.create_portrait_application` constructs a WSGI application from a staged publication directory, the official DefaultPackage and PetAnimPackage binaries, and the display-to-model aliases decoded from the official ConfigPackage. The application verifies the mapping and database together. The catalog combines the release's pet and skin resource IDs with the official body index. A known ID with an unavailable original returns 503. Assets use bounded requests to the official sources.

Run `uv run python -m unittest discover -s patches/portrait-mappings` from the repository root. The runtime catalog replay verified 31 corrected file digests against real manifests and raw resources, along with one ordinary portrait, one known missing resource and an unknown ID. Production needs a host that can provide the verified inputs, refresh them together, forward the raw URI and record review events. Verify the deployed route, disconnected-client behavior, matching release and Pages digests and live consumers before retiring old assets.

Start a loopback preview by passing the publication directory, the two official
package manifests and an aliases JSON object keyed by decimal display ID.

```sh
uv run python patches/portrait-mappings/portrait_application.py publication/ default.bytes model.bytes aliases.json
curl -i http://127.0.0.1:8080/v1/portraits/823.png
```

The preview uses the Python standard-library server and fetches raw bundles
from their official origins. A deployment can mount
`portrait_live.LivePortraitApplication(publication, review)` on a WSGI host
that supplies the raw URI. It checks the three official package versions every
five minutes by default and rebuilds the resolver together when they change.
A failed refresh returns 503 until the next successful check. Deploy each
verified Release directory as an immutable generation.

For Gunicorn, place the Release's database, verified checksum marker, mapping
index and mapping together in that directory. Set
`SEER_PORTRAIT_PUBLICATION` to its absolute path. From the repository root:

```sh
uv run --with gunicorn gunicorn --pythonpath patches/portrait-mappings \
  --bind 127.0.0.1:8080 --workers 2 --threads 4 --timeout 120 \
  'portrait_service:from_environment()'
```

Route only `/v1/portraits/` from the public proxy and forward the unmodified
request target. Each worker refreshes the official catalogs independently.
