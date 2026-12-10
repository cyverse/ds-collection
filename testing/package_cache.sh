#!/usr/bin/env bash
#
# Helpers for the package cache, the volumes the test environment's containers keep their package
# manager caches in between environments. testing/env/package-cache.yml declares the volumes.
# Callers of package_cache::remove must source docker_volume.sh first.
#
# Environment Variables:
#  ENV_NAME       the test environment's name, from testing/config.inc
#  PACKAGE_CACHE  0 turns the package cache off; it's on otherwise
#
# © 2026 The Arizona Board of Regents on behalf of The University of Arizona.
# For license information, see https://cyverse.org/license.

# Succeeds unless PACKAGE_CACHE turns the package cache off.
package_cache::enabled() {
	[[ "${PACKAGE_CACHE-1}" != 0 ]]
}


# Deletes the package cache's volumes, so the next environment downloads its packages and
# repository metadata afresh.
# Output:
#  the name of each volume deleted, and an error if any can't be deleted
package_cache::remove() {
	if ! docker_volume::remove_matching "^$ENV_NAME-pkgcache-"; then
		printf "Couldn't delete the package cache. If Docker says a volume is in use, stop the test environment first.\n" >&2
		return 1
	fi
}
