# NC34 OCI candidate installed and rollback receipt — 2026-12-26

## Selected artifact and scope

- Disposable disposable hypervisor VM 1902 runs Debian 13.8 with 8 GiB RAM and a 40 GiB disk; its backup flag is disabled. production storage and production IC were not changed.
- The selected common image is `ghcr.io/pi0n00r/genasis-nextcloud34-common:34.0.7-candidate-5eef1caad232b54db02991e80ada3881549f9b00-51923195272@sha256:5e1f3d4f8b4a94e3c1af4a8496c6050af7d9d648955fb86c4088e5cfbcba72e7`. The index contains the linux/amd64 manifest `sha256:cdf3a4c77df9389b3f86b7fc83d9bab265b893f8cc027167864916b3a1b27b73`.
- The candidate source is `5eef1caad232b54db02991e80ada3881549f9b00`; its app lock SHA-256 is `3d27e358fb29058fa7270a38639bcd964bd43c7cd8342e3cab8ee2a9209b0f9d`. This receipt qualifies the OCI candidate on a disposable fixture, not a final tag or catalog package.

## Installed runtime

- Fresh installation from the exact candidate index reached HTTP 200 on `/status.php`. `occ status` returned Nextcloud 34.0.7, installed=true, maintenance=false, needsDbUpgrade=false. All eight Compose services—cron, HaRP, Imaginary, Nextcloud, nginx, Notify Push, PostgreSQL, Redis—were running and healthy.
- The configured Nextcloud container user is UID/GID 568. `occ` run as that user succeeded and its config directory was writable; an exploratory `docker exec -u www-data` used UID 33 and produced a misleading write warning, not an image defect.
- Enabled PHP apps were AppAPI 34.0.0, Assistant 3.5.3, Bridgette 0.5.3, Calendar 6.7.2, Calendar Dashboard 0.1.0, Deck 1.18.7, and Notify Push 1.5.1. Context Agent 2.13.0 was registered through the HaRP daemon. Dashboard OCS exposed the Calendar Dashboard widget; full UI behavior was not tested.
- A disposable TLS/WSS reverse proxy on the guest served the same origin at `https://disposable.internal:8443`. `notify_push:setup` passed its functional checks over that route, capabilities advertised `wss://disposable.internal:8443/push/ws`, and a trusted WebSocket Upgrade returned HTTP 101. Its certificate SHA-256 is `8941851004283b4581b92b30c2004eeca1ab3d9eab008de8db1a6a05dfe1872a`.

## Upgrade and rollback

- The retained 34.0.6 image `ghcr.io/pi0n00r/nextcloud-fpm:34.0.6-fpm-6e24ee63@sha256:f209852412e8cc3d18708a9d34e3a1c77c3e60083d9f839d8fadeaee36ca93f6` booted healthy on a separate disposable data fixture. An authenticated WebDAV probe file SHA-256 was `7d466a0d744ddfbd44feed4a038bc50666baa492e84fdd7f3f639533026808e2`.
- After stopping all fixture services, data, database, code/config, HaRP certificates and the Redis volume were archived together. The retained pre-upgrade archive SHA-256 was independently re-read as `1ab858a1887990490728dbb29ab0899feb8fc072daadba200d2d1add2fa86b44`.
- Replacing the old image with the exact candidate image upgraded that same fixture to healthy Nextcloud 34.0.7. Container logs show `05-nc34-pinned-apps.sh` ran in pre-upgrade before `Update successful`; before-starting pinned-app and App Store restoration hooks then completed. The probe file SHA-256 was unchanged; the temporary App Store override was absent.
- Restoring the stopped archive and old image rebooted healthy Nextcloud 34.0.6 with the same probe SHA-256. Repeating the upgrade returned healthy 34.0.7; at final readback the probe SHA-256 was still `7d466a0d744ddfbd44feed4a038bc50666baa492e84fdd7f3f639533026808e2` and all eight services were healthy.

## Isolated Client Push boundary

- A single disposable Deck fixture was created: board 2, stack 5, card 6, assigned to test principal `nc34test`, due 2026-12-26T09:44:06Z. Independent authenticated OCS readback showed exact Deck due notification ID 7; the only earlier notification was unrelated first-run ID 6.
- OC's isolated IC receipt is `OC-NC34-IC-QUALIFICATION-20261226.md`, SHA-256 `764c3a33f332cf21cc03e6ce50d17459ccdab782422b5a82d5807fe810e3c2f2`. It reports one reconciled immutable `notification:7` event, duplicate replay inserting zero additional events, and zero dispatch attempts. That separate receipt governs IC source compatibility; it does not establish recipient delivery or production rollout.

## Boundaries

- This is disposable installed, upgrade, rollback and source-ingestion evidence, not proof of production data/DB/secret recovery coverage. The direct installer `--apply` remains disabled pending a complete mount-recovery contract and exact final-image repin. Catalog 1.2.3, final OCI tag, installed catalog migration, train selection, and production deployment remain separate gates.
- VM 1902 and the single fixture were still retained for evidence custody when this receipt was written; teardown must be read back before disposable hypervisor's Sunday 2026-12-27 01:00 Toronto all-VM backup.

Public copy redacts host and network labels. Private original SHA256: 084c1618ae1451970058e84e2cb602db6f658d4d4b544e586ed7c41fa01a2687.
