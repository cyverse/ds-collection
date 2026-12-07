#!/usr/bin/env bash
#
# Helpers for the package cache, the volumes the test environment's containers keep their package
# manager caches in between environments. testing/env/package-cache.yml declares the volumes.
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
#  the name of each volume deleted, and an error if a running environment is using one
package_cache::remove() {
	# The name filter matches any part of a name, so other environments' volumes could match too.
	local volumes
	readarray -t volumes < <(
		docker volume ls --quiet --filter name="$ENV_NAME"-pkgcache- \
			| grep --extended-regexp "^$ENV_NAME-pkgcache-" )

	if [[ -z "${volumes-}" ]]; then
		return 0
	fi

	if ! docker volume rm "${volumes[@]}"; then
		printf 'Some package cache volumes are in use; stop the test environment first\n' >&2
		return 1
	fi
}
