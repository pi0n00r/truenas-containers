# Context Agent Deck fix

This versioned image overlays only `ex_app/lib/all_tools/deck.py` from the
upstream-merged [Deck move fix](https://github.com/nextcloud/context_agent/pull/389)
onto Nextcloud's Context Agent 2.13.0 image. The workflow verifies the exact
upstream source commit and module SHA-256 before building. It publishes only
the `2.13.0.1` release tag, never a public candidate tag.

The NC34 deployment lock and AppAPI registration XML must pin the resulting
image digest and version separately. A successful image build alone is not an
installed Nextcloud qualification.
