# Accepted image promotion gate

The candidate OCI image is indexed by digest
sha256:5e1f3d4f8b4a94e3c1af4a8496c6050af7d9d648955fb86c4088e5cfbcba72e7
and came from payload source commit
5eef1caad232b54db02991e80ada3881549f9b00.

The final-promotion workflow cannot run successfully until a reviewed
promotion-approval.json is committed here with schema 1, that exact
payload_source_sha and candidate_digest, and nonempty installed_receipt,
rollback_receipt, and client_push_ic_receipt fields. Receipt identifiers
must reference exact disposable installed, recovery, and IC compatibility
evidence; no secret values belong in this record.

After that gate, a manual workflow copies the existing OCI index to the
final 34.0.7-<payload source SHA> tag. It does not rebuild. It refuses to
overwrite a final tag bound to a different digest and verifies the final
registry digest. The separate geNASis catalog package 1.2.3 and direct
installer must be repinned and qualified before user-facing selection.
