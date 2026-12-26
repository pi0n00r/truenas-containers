# Accepted image promotion gate

The candidate OCI image is indexed by digest
sha256:5e1f3d4f8b4a94e3c1af4a8496c6050af7d9d648955fb86c4088e5cfbcba72e7
and came from payload source commit
5eef1caad232b54db02991e80ada3881549f9b00.

The workflow requires a separately reviewed promotion-approval.json committed
here with schema 1 and the exact payload source SHA and candidate digest.
Each installed_receipt, rollback_receipt, and client_push_ic_receipt field
must be an object with path and sha256 matching the fixed paths and hashes
in the workflow. The referenced receipt files are committed in receipts/
and are rehashed at promotion time. The same NC receipt covers both
installation and rollback; the OC receipt covers isolated Client Push to IC
source ingestion and duplicate suppression. Neither receipt claims
production recovery or recipient delivery.

The reviewed approval file is included after disposable qualification. A manual workflow
copies the existing OCI index to the final 34.0.7-<payload source SHA> tag
without rebuilding. It refuses to overwrite a divergent final tag and
reads back the registry digest. The geNASis catalog chart and direct
installer require their own exact repin and qualification.
