FROM ghcr.io/pi0n00r/nextcloud-fpm:34.0.7-fpm-7f943c50@sha256:671ec32a8ad28325fe7097b18b7f92d021e105617b05b72528804334bcbe0b79

ARG LOCK_SHA256
LABEL org.opencontainers.image.title="geNASis Nextcloud 34 common candidate" \
      org.opencontainers.image.version="34.0.7-candidate" \
      org.opencontainers.image.description="Nextcloud 34 with offline pinned PHP app staging" \
      com.genasis.nc34.lock-sha256="${LOCK_SHA256}"

COPY --chown=568:568 image/staged/apps /opt/nc34-pinned/apps
COPY --chown=568:568 image/staged/manifest.json /opt/nc34-pinned/manifest.json
COPY --chown=568:568 image/appstore-disabled.config.php /opt/nc34-pinned/appstore-disabled.config.php
COPY --chown=568:568 image/selected-apps.sh /opt/nc34-pinned/selected-apps.sh
COPY --chmod=755 image/stage-pinned-apps.sh /opt/nc34-stage-pinned-apps.sh
COPY --chmod=755 image/hooks/pre-installation.sh /docker-entrypoint-hooks.d/pre-installation/05-nc34-pinned-apps.sh
COPY --chmod=755 image/hooks/pre-upgrade.sh /docker-entrypoint-hooks.d/pre-upgrade/05-nc34-pinned-apps.sh
COPY --chmod=755 image/hooks/before-starting.sh /docker-entrypoint-hooks.d/before-starting/00-nc34-pinned-apps.sh
COPY --chmod=755 image/hooks/after-configure.sh /docker-entrypoint-hooks.d/before-starting/20-nc34-restore-appstore.sh
