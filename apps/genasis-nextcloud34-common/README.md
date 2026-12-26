# geNASis Nextcloud 34 common image candidate

This directory stages the pinned PHP app archives on the selected Nextcloud
34.0.7 FPM base. The source was selected from NC's r11 source candidate
(SHA256 6e172c966ff829857895f73001b8cab4de114723de74594ec18813a65214029a).
The current lock is a candidate and is not a production image acceptance.

Run prepare-source.sh on a clean source checkout to download only the
lock-listed archives over HTTPS, verify each SHA256, verify the selected
Nextcloud FPM configure scripts, apply the reviewed Calendar widget patch,
and create image/staged. The image build uses the Dockerfile in this
directory and the directory itself as context. image/cache and image/staged
are untracked; raw archives are excluded from the Docker context. The stage
manifest binds every extracted app tree to the lock.

The separate manual GitHub Actions workflow is the publication path. It
requires an exact reviewed source commit and produces a candidate tag starting with 34.0.7-candidate- and containing the
source commit. Consumers must pin the returned OCI digest. After installed
qualification, a separate reviewed promotion must bind the same digest to a
final 34.0.7-<source SHA> tag; this workflow does not promote it. The catalog and direct installer must not select a candidate until
its installed, rollback, and notification integration gates pass.
