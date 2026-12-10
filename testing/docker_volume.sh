#!/usr/bin/env bash
#
# Helpers for the Docker volumes the test environment keeps between environments.
#
# © 2026 The Arizona Board of Regents on behalf of The University of Arizona.
# For license information, see https://cyverse.org/license.

# Deletes the Docker volumes whose names match an extended regular expression.
# Input:
#  $1  the ERE the whole of a volume's name must match, anchored with ^ and $
# Output:
#  the name of each volume deleted, and Docker's error if any can't be listed or deleted
docker_volume::remove_matching() {
	local pattern="$1"

	local names
	if ! names="$(docker volume ls --quiet)"; then
		return 1
	fi

	local volumes
	readarray -t volumes < <(grep --extended-regexp "$pattern" <<< "$names")

	if [[ -z "${volumes-}" ]]; then
		return 0
	fi

	docker volume rm "${volumes[@]}"
}
