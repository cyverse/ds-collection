FROM almalinux:9

# chkconfig is left out so the role's chkconfig tasks have something to do.
RUN dnf --assumeyes install epel-release && \
	dnf config-manager --set-enabled crb && \
	dnf --assumeyes install \
		procps-ng \
		python3 \
		python3-dnf-plugin-versionlock \
		sudo && \
	dnf clean all && \
	rm --force --recursive /var/cache/dnf
