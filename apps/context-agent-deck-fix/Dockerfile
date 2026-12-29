# syntax=docker/dockerfile:1.7
FROM ghcr.io/nextcloud/context_agent:2.13.0@sha256:2eb3fead9e0d66fe62cf3a47eb929acea171d1b1f46ffc660790d190c5f5b8c9

COPY --chmod=644 deck.py /ex_app/lib/all_tools/deck.py

LABEL org.opencontainers.image.title="Context Agent"
LABEL org.opencontainers.image.version="2.13.0.1"
LABEL org.opencontainers.image.source="https://github.com/pi0n00r/truenas-containers"
LABEL org.opencontainers.image.description="Nextcloud Context Agent 2.13.0 with upstream Deck move fix"
