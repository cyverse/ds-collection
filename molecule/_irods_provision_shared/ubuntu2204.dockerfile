FROM ubuntu:22.04

ARG DEBIAN_FRONTEND=noninteractive

RUN apt-get update && \
	apt-get install --yes ca-certificates gnupg lsb-release python3 sudo && \
	apt-get clean autoclean && \
	rm --force --recursive /var/lib/apt/lists/*
