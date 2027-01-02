"""Hosts with the built-in native backend, as in boot/bootstrap.sh."""
import platform

OWN = (platform.system(), platform.machine()) in (
    ('Darwin', 'arm64'), ('Linux', 'aarch64'), ('Linux', 'x86_64'))
