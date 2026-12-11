# testing

This folder contains the test harness for the DS playbooks. It consists of a simplified Data Store and a playbook runner.

## The Environment

The environment consists of a set of containers. The `amqp` container hosts the RabbitMQ broker that in turn hosts the `irods` exchange, where the Data Store publishes messages to. The `dbms_configured` container hosts the PostgreSQL server that in turn hosts the ICAT DB. The iRODS servers all run on AlmaLinux 9, except the containerized resource servers, whose image is based on Ubuntu 22.04. The `webdav_configured` and `webdav_unconfigured` containers run AlmaLinux 8. `webdav_configured` starts with davrods 4.3.0_1.5.0, an earlier release than `webdav.yml` installs, so the tests cover upgrading davrods. They, the `amqp` and `sftp` containers, the `dbms_configured` and `dbms_unconfigured` containers, and the containerized resource server hosts boot systemd, so playbooks can start, stop and enable their services; the other containers run only sshd and the services their images start. The `provider_configured` container hosts a configured iRODS catalog service provider. The `provider_unconfigured` container hosts an unconfigured service provider. The `consumer_configured` container hosts a configured catalog service consumer acting as a resource server for `replRes` and `ingestRes`. The `consumer_unconfigured` container hosts an unconfigured service consumer. Finally, `consumer_containerized_alma`, `consumer_containerized_alma9` and `consumer_containerized_ubuntu` are unconfigured AlmaLinux 10, AlmaLinux 9 and Ubuntu 24.04 hosts for containerized resource servers. Each runs its own Docker daemon, so `irods_resource_container.yml` can build and start the `irods-rs` container on it.

## Requirements

The harness needs Docker with the Compose v2 plugin (`docker compose`), and bash 4 or later for the scripts that use associative arrays. The inventories name containers the way Compose v2 does, so the older `docker-compose` v1 binary resolves to host names that don't exist.

On macOS the scripts stick to options the BSD tools share with the GNU ones, and `portability.sh` papers over the differences that remain, so no GNU coreutils install is needed. What is needed:

* macOS 12.3 or later, the first release whose `readlink` accepts `-f`.
* bash 4 or later ahead of `/bin/bash` on `PATH`, since macOS ships bash 3.2.
* An x86_64 Docker daemon. iRODS publishes x86_64 packages only, which is why the compose file and the image builds ask for `linux/amd64`. On Apple Silicon, run a fully emulated x86_64 virtual machine — for example `colima start --arch x86_64`, which needs `qemu` and `lima-additional-guestagents` installed. Do not use Rosetta translation: iRODS cannot run under it, because every translated process's `/proc/<pid>/exe` points at the translator outside the container, which aborts `irodsctl`, and the server then accepts connections without servicing them.

The test scripts give the tester container a terminal only when they have one, so they also run from scripts and CI jobs. `--inspect` needs a terminal.

## Building the Harness

There are two convenience scripts for building the docker images for the environment. `build` builds all the required images, and `clean` deletes them. `clean` also deletes the [package cache](#the-package-cache) and the volumes the containerized resource server hosts keep Docker's storage in. Those hosts' volumes outlive each environment, so that the hosts build the `irods-rs` image from Docker's cache after the first run; the environment controller removes the containers those hosts' Docker daemons have when it stops, but keeps their images and build cache.

The environment only builds the images it's missing, so run `build` again after pulling changes to the environment. An image left from before them won't match. For example, the `dbms_configured` image puts the configured consumer's host name in the catalog when it's built, so renaming that host leaves an older image's catalog pointing at a host that no longer exists.

The environment's images build `FROM` the `test-env-base` images, which a buildx builder that uses the `docker-container` driver can't see in Docker's image store. So unless `BUILDX_BUILDER` names a builder, the build scripts and `env/controller` use the Docker driver builder of the current Docker context, whatever builder is selected.

## The package cache

Each test starts a fresh environment, but the environment's containers keep their dnf and apt caches in volumes that outlive it, so a test reuses the packages and repository metadata earlier tests downloaded instead of fetching them again. In trials this cut the time of the tests that install packages by a third to two thirds, and a full `test-all` run by about a quarter, and it makes the tests less sensitive to slow package mirrors. The first run after the cache is deleted downloads everything, as runs without it do.

The cache holds repository metadata until it expires, so a package a repository published after the metadata was fetched may not be visible. To start afresh, stop any running test environment and delete the cache:

```bash
testing/clean-package-cache
```

To run without the cache, set `PACKAGE_CACHE=0`, e.g., `PACKAGE_CACHE=0 testing/test-all`. `clean` deletes the cache too, along with the images. `env/package-cache.yml` declares the volumes, one or two for each service; the two `dbms_unconfigured` replicas have none, since apt fails rather than waits when another container holds a shared cache's lock.

## Testing

`test-playbook` is a convenience script for running a playbook against the testing environment. This script will bring up the environment, run the playbook and any tests, and then tear down the environment. It performs the tests in the following order.

1. If there is a setup playbook, it runs this playbook.
1. If there is a playbook to test, it does the following.
   1. It performs a syntax checkout on the playbook under test.
   1. It runs the playbook on the testing inventory.
   1. If there are any tests of the playbook, it runs those tests.
   1. It performs an idempotency check of the playbook.
1. If the inspect option was provided, it opens a command prompt.

Before testing, the tester waits for every host to accept SSH connections, and for each configured iRODS server to accept connections on port 1247.

Tests can be defined for a given playbook. They should be placed in a playbook with the same name inside the `playbooks/tests` folder.

`test-playbook --save-setup` runs only the setup playbooks, then saves the iRODS servers and DBMS they configure as the setup snapshot, images tagged `<version>-setup`, or `<from>-to-<to>-setup` with `--upgrade-from`. `test-playbook --from-setup` starts the environment from that snapshot instead of a fresh one, so a test can skip its setup playbooks while you iterate on it. There's one setup snapshot per release, whatever setup made it, and `test-all` replaces it and deletes it when it runs the tests that share a setup. `testing/env/controller testing/config.inc remove-setup` deletes it, and `testing/env/clean` deletes it with the other images. The unconfigured consumer's image changed for the snapshot, so if yours was built before it, run `testing/build` first; otherwise the consumer never starts iRODS from the snapshot.

```bash
testing/test-playbook -I hosts-unconfigured-consumer -S irods_runtime_init,irods_resource_server --save-setup
testing/test-playbook -I hosts-unconfigured-consumer -P avra_usage --from-setup
```

`test-playbook --irods-version <version>`, or the `IRODS_VERSION` environment variable, runs the configured iRODS servers on another iRODS release, such as 4.3.4, and passes it to the setup playbooks, the playbook under test, and its tests as `irods_version`. Tests that check an iRODS version should compare against `_irods_version` from `playbooks/group_vars/all/irods.yml`, not a literal release.

`--to-version` is another name for `--irods-version`. `test-playbook --upgrade-from <version>`, or the `IRODS_UPGRADE_FROM` environment variable, starts the configured iRODS servers on `<version>` instead, then upgrades them to the `--irods-version` release with `irods_upgrade.yml`, before any setup playbook runs. The playbooks and tests then run against the upgraded servers, e.g., `testing/test-playbook -u 4.3.1 -v 4.3.4 -P irods_cfg -I hosts-configured` tests `irods_cfg.yml` on servers upgraded from 4.3.1 to 4.3.4. `test-plugin` doesn't take the option, but it honors `IRODS_UPGRADE_FROM`, and `test-rules` takes it too. The environment controller does the upgrade, which adds about a minute and a half to each start.

Upgrading stock servers shows the new release runs, not that an upgraded Data Store works, so the rule tests and `irods_upgrade.yml`'s test start from a deployed Data Store. When `PREPARE_DATA_STORE` is set, the environment controller deploys the Data Store at the release the servers start on, the way `test-rules` prepares its environment. When it's upgrading them too, it then runs `playbooks/tests/irods_upgrade_seed.yml`, which adds a replicated data object and queues a delayed replication of another, and upgrades the deployed Data Store, including the unconfigured consumer it provisioned. `test-rules` always sets it, so with `--upgrade-from`, the rule tests check the rule bases the upgrade left rather than freshly deployed ones. `test-playbook` sets it for `irods_upgrade`, whose test then checks that the seeded data survived the upgrade and that the queued replication runs on the upgraded servers.

`irods_upgrade.yml` doesn't upgrade the containerized resource servers. Running `irods_resource_container.yml` with the new `irods_version` does, by rebuilding their image. When `PREPARE_CONTAINERS` is set and the environment controller is upgrading, it first deploys them with `irods_resource_container.yml` at the release the servers start on, runs `playbooks/tests/irods_resource_container_seed.yml`, which puts a data object on a resource on each, and leaves them on that release. After upgrading the other servers, the controller runs `playbooks/tests/irods_resource_container_mixed.yml`, which copies that data object through each containerized server and through the upgraded catalog provider while the releases are mixed. `test-playbook` sets it for `irods_resource_container`, whose test then checks that the playbook upgraded them: each server runs the new release with its rule bases, and the seeded data and both copies are intact.

iRODS 4.3.1 occasionally segfaults while starting ([irods/irods#7747](https://github.com/irods/irods/issues/7747), fixed in 4.3.3). Both the EL7 and EL9 builds crash this way, in `libirods_plugin_dependencies.so`. When it happens, the playbook fails with `iRODS server failed to start` or `iRODS server failed to restart`, usually in a restart handler or in `setup_irods.py`. Sometimes the server crashes just after a restart reports success, and the next task that talks to it fails with `Could not connect to specified host and port: <host>:1247`. The servers that depend on the crashed one then fail to start as well. The host's kernel log records every crash, so `journalctl -k | grep irodsServer` shows whether a failure was this bug.

So that these crashes don't fail a test, `test-playbook`, `test-plugin`, `test-rules`, and `test-leaks` retry once, using `irods_crash.sh`. When a run fails and its output contains any of these messages, the script tears down the environment, brings up a fresh one, and runs everything again. A server that fails to start for any other reason fails the retry too, so the retry doesn't hide real problems. `test-playbook` and `test-plugin` don't retry with `--inspect`, because the inspection shell needs the terminal and its output isn't captured. A configured server that never accepts connections fails the wait before testing with `iRODS server failed to start`, so it's retried too.

## Running every test

`test-all` runs each playbook's test with the inventory and setup playbooks it needs, each plugin's test with `hosts-configured`, and the iRODS rule tests, each in a fresh environment. It also runs the resource server image test, which needs no environment. It prints a line per test as it finishes, then how many passed and which failed, and writes each test's output to a log in `./test-results`, or the directory given with `-o`. It exits nonzero if any test failed.

```bash
testing/test-all                         # every test
testing/test-all -v 4.3.4                # every test, on iRODS 4.3.4
testing/test-all -u 4.3.1 -v 4.3.4       # every test, on servers upgraded from 4.3.1 to 4.3.4
testing/test-all --list                  # the IDs of the tests
testing/test-all playbook/irods_cfg rules  # the named tests
```

A playbook test that needs an inventory other than `hosts-all`, or setup playbooks, is listed in the `PLAYBOOK_INVENTORIES` and `PLAYBOOK_SETUPS` tables at the top of the script. Add a new test there when it needs them.

Several playbook tests share the setup `SHARED_SETUP` names, `irods_runtime_init` then `irods_resource_server`, which takes a few minutes. When at least two of the selected tests need it, `test-all` runs it once first with `test-playbook --save-setup`, reporting it as `setup snapshot` with its output in `setup.log`, and those tests start from the setup snapshot instead of running it. The snapshot is deleted when the run ends. If the setup fails, each of those tests runs it itself, so its log shows the failure. A new test that needs exactly this setup belongs in `PLAYBOOK_SETUPS` with `"$SHARED_SETUP"`, and must use the `SHARED_SETUP_INVENTORY` inventory.

`test-all --upgrade-from <version>` runs every test on servers upgraded from `<version>` to the `--irods-version` release. Rather than upgrade each test's environment, it upgrades one first, reporting it as `upgrade from <version>` with its output in `upgrade.log`, and saves the configured iRODS servers, the unconfigured consumer, and the DBMS as images tagged `<from>-to-<to>`. Each test then starts a fresh environment from those images, and the images are deleted when the run ends. If the upgrade fails, no test runs. `rules` and `playbook/irods_upgrade` are the exceptions: each upgrades a deployed Data Store of its own, since the upgrade is what they check. `playbook/irods_resource_container` is one too, since it upgrades the containerized resource servers, which the images don't hold. `image/irods-rs` builds the `--irods-version` release's image and uses no environment. When only these are selected, no snapshot is made. The setup snapshot is made from those images, so the tests that start from it run on the upgraded servers too. Without `--upgrade-from`, the `irods_upgrade` test only checks that the playbook leaves servers already on the release alone.

## The resource server image

`test-rs-image` tests the `irods-rs` image the containerized resource servers run, without the environment. It builds the image from `playbooks/files/irods/docker-rs/build` on the Docker host, with the build arguments `irods_resource_container.yml` gives it, including the NetCDF plugins for the releases before 4.3.2. It then checks, inside a container of the image, that:

* every installed iRODS package other than the externals is the release,
* `irods-server`, `irods-runtime`, `irods-icommands`, the S3 plugin and any NetCDF plugins are installed,
* the `irods` account and `/etc/irods`, `/var/lib/irods` and `/var/lib/irods/.irods` have the host account's IDs, and
* the entrypoint and `irodsServer` are executable.

It removes the image when it's done. A build downloads the packages from packages.irods.org, so it takes a few minutes.

```bash
testing/test-rs-image            # the image for iRODS 4.3.1
testing/test-rs-image -v 4.3.4   # the image for iRODS 4.3.4
```

`irods_resource_container.yml`'s test checks the `irodsctl` adapter's commands against a fake `docker`. It then checks the resource server the playbook started on each containerized host: that its container runs, restarts through the adapter, and logs to `/var/log/irods/irods.log`, and that a resource on it takes a put and a get, keeps the data in the host's vault, and serves it to the catalog provider. It also runs a Data Store rule on the server with `irule` that runs a command script with `msiExecCmd`, so the script runs in the server's container. Finally, it runs `irods_cfg.yml`, which configures these servers too, and checks that the configuration files didn't change and the server still answers. It also checks that `irods_cfg.yml`, run in check mode with another release, refuses each containerized server, whose image runs a different one. It uses the `hosts-containerized` inventory, whose only catalog provider is the configured one, so that `irods_cfg.yml` can run.

## The iRODS rule tests

The `unittest` modules in `playbooks/tests/rules` test the rule logic against a live server. `test-rules` starts the environment, prepares it for them, runs them, prints a summary, and stops the environment. It exits nonzero if any module failed.

```bash
testing/test-rules                   # every module
testing/test-rules cyverse_logic     # the named modules
testing/test-rules -v 4.3.4          # every module, on iRODS 4.3.4
```

As with `test-playbook`, `--irods-version`, or `IRODS_VERSION`, runs the configured iRODS servers on another release and passes it to the setup playbooks as `irods_version`. Without it, `irods_resource_server.yml` would provision the servers for the default release.

A freshly started environment lacks several things the tests depend on, so before running them `test-rules` does the following. Preparing the environment takes about four minutes on an x86_64 host.

* It runs `irods_cfg.yml` to deploy the Data Store's rule bases, which the provider image doesn't install. Without them, every rule call fails with `NO_MICROSERVICE_FOUND_ERR`.
* It runs `irods_runtime_init.yml` to create the `rodsadmin` group. Without it, every user creation fails with `CATALOG_ALREADY_HAS_ITEM_BY_THAT_NAME`.
* It runs `dbms_icat.yml` to create the `r_transfer_totals` table, which `cyverse_transfer_tracking.py` empties in every `tearDown`.
* It runs `irods_resource_server.yml` and the four `*_usage.yml` playbooks to create the AVRA, ESIIL, NCEMS, and PIRE resources and collections.
* It restarts every iRODS server in test mode, which writes the `/var/lib/irods/log/test_mode_output.log` that many tests read.

Each module runs in its own container, since a module that stops partway can leave a mock rule base deployed.

## A standalone Data Store

`standalone-env` runs the environment as a small Data Store for testing other services, such as data-info, against the Data Store's rules. `up` starts the environment, prepares it the way `test-rules` does except for the restart into test mode, and leaves it running. If preparing fails, it stops the environment. It refuses to start while any container of the environment exists, so a failed `up` can't stop one that's already running. `down` stops it.

```bash
testing/standalone-env up                  # start it on iRODS 4.3.1
testing/standalone-env -v 4.3.4 up         # start it on iRODS 4.3.4
source <(testing/standalone-env info)      # set the connection variables
testing/standalone-env down                # stop it
```

It publishes the catalog service provider's port 1247 and the ICAT DB's port 5432 on the host's loopback interface. `IRODS_HOST_PORT` and `ICAT_HOST_PORT` choose other host ports when those are taken. `info`, which `up` runs once the environment is ready, prints the connection settings as `export` statements: the iRODS host, port, zone, admin account and default resource, and the ICAT DB's host, port, name, user and password. It reads the ports from Docker and the ICAT DB settings from the catalog service provider's `server_config.json`, so it fails when the environment isn't up. A client in a container on the environment's Docker network should use the container host names that `info` prints in its comments instead.

The environment has no users other than the admin accounts; a test suite creates the ones it needs with the admin account. Nothing publishes the resource servers, so a client on the host can't follow iRODS when it redirects a transfer to the resource server that holds the data. A client that needs that should run in a container on the Docker network.

The other test scripts run the same environment under the same name, so running one of them while the standalone Data Store is up replaces its containers and then stops it.

## Molecule

The roles are tested with the molecule scenarios in `molecule/`, which run on the host rather than in this environment. `test-molecule` runs them with the setup they need.

```bash
testing/test-molecule                              # every scenario
testing/test-molecule haproxy irods_cfg_upgrade    # the named scenarios
testing/test-molecule -v 4.3.4 irods_cfg_update    # on another iRODS release
```

The `irods_cfg` and `irods_provision` scenarios install iRODS 4.3.1 unless `-v/--irods-version` or `IRODS_VERSION` names another release, and `irods_cfg_client` validates against that release's client schema. `irods_cfg_upgrade` and `irods_provision_upgrade` start from that release and upgrade to `IRODS_UPGRADE_VERSION`, default 4.3.4, and fail if that isn't later. Both `irods_provision` scenarios run on Alma 9. In `irods_provision_upgrade`, the upgrade removes stale package locks and the NetCDF modules and installs chkconfig. Running molecule directly honors the same variables.

It runs each scenario even when an earlier one fails, prints a summary, and exits nonzero if any failed. Along the way, it does the following.

* It tests a copy of the working tree, uncommitted changes included, placed at `ansible_collections/cyverse/ds` in a temporary directory. `irods_cfg_upgrade` calls `json_patch` by its bare name, which Ansible resolves only when the playbook itself sits at such a path, so a symlink isn't enough.
* It installs `requirements.txt` and the `requirements.yml` collections into `.venv-molecule` at the collection root, and reinstalls them when either file changes. With `uv` it uses Python 3.12, since ansible-core 2.18 supports controller Pythons 3.11 through 3.13; without it, it uses `python3`. Delete `.venv-molecule` to force a clean install.
* It puts `.venv-molecule/bin` first on `PATH`, because molecule runs whichever `ansible` it finds there.
* It sets `DOCKER_HOST` from the current Docker context when it isn't already set, because molecule reaches Docker through the Python SDK, which ignores contexts. This matters for daemons like colima's.
* It points `ANSIBLE_HOME` into the temporary directory. Otherwise molecule installs the collection under test and the scenarios' Galaxy roles into `~/.ansible`, where they shadow any other `cyverse.ds`.

The `postgresql`, `haproxy`, `rabbitmq`, `firewalld`, and `irods_cfg_initialize` scenarios boot systemd in privileged containers. Their Dockerfiles embed `testing/env/base/systemd.sh`, like the testing environment's systemd images, so editing that script changes them too. The `postgresql` scenario skips `no_testing` tasks, because the role's huge pages and swappiness tasks would change the host's kernel settings.

## PEP memory leaks

Defining some PEPs makes the iRODS agent serving a connection leak memory in proportion to the data it moves, whatever the PEP's body does (see irods/irods#8106). `test-leaks` measures this so a baseline can be recorded and a fix checked against it.

```bash
testing/test-leaks                                     # iRODS 4.3.1
testing/test-leaks --irods-version 4.3.5               # iRODS 4.3.5
testing/test-leaks --data-store-rules                  # with the Data Store's rule bases
testing/test-leaks --cases testing/leak-check/exec_cmd_cases.yml
testing/test-leaks -o /tmp/leaks -- -e leak_check_threshold_mib=32
```

It starts the environment, runs `leak-check/leak_check.yml` against the catalog service provider, prints a summary, and stops the environment. Options after `--` go to `ansible-playbook`. The default run takes about five minutes.

The probe, `leak-check/files/leak_probe.py`, runs each workload and size once as a control, with no PEP defined, and once for each PEP in `leak_check_peps`, defined with an empty body. It samples the resident memory of the agent serving the workload, and the difference between a PEP's growth and its control's is the leak. The workloads target `leakCheckResc`, a resource on the provider, since a resource elsewhere would move the work to another server's agent.

| Workload   | Client             | Requests                                                | Sizes
| ---------- | ------------------ | ------------------------------------------------------- | ------------
| `put`      | `iput -r`          | one `DATA_OBJ_PUT` per file                             | small, large
| `bulk_put` | `iput -b -r`       | `BULK_DATA_OBJ_PUT`, many files per request             | small
| `write`    | python-irodsclient | one `DATA_OBJ_WRITE` per operation, to one data object  | small, large
| `read`     | python-irodsclient | one `DATA_OBJ_READ` per operation, from one data object | small, large

`small` is 1000 operations of 64 KiB and `large` is 100 of 4 MiB, so a leak per byte can be told from a leak per request. Transfer buffers swing an agent's memory by tens of MiB, so growth is measured on the floor: the rise of the lowest sample from the run's first quarter to its last, extrapolated over the run. `LEAK?` marks a leak over `leak_check_threshold_mib`, 16 MiB by default. The `agents` column counts the agents that served the workload out of all that started during it. The results, with every sample, go to `alma9-<version>.json` in `./leak-check-results`, or the directory given with `-o`.

* `--data-store-rules` deploys the Data Store's rules with `irods_cfg.yml`, `irods_runtime_init.yml`, and `dbms_icat.yml`, then runs each workload in `leak_check_workloads` once against them, with no PEP added and no control, so the leak is the agent's whole growth. The environment has no AMQP broker, so `amqp-topic-send` is replaced with a script that succeeds without output, the way a real publish does; otherwise every failed publish would add `msiExecCmd`'s leak. The results file ends in `-data-store.json`.
* `--cases <file>` runs the cases in a vars file under the stock rule bases; it can't be combined with `--data-store-rules`. The file can set any of the playbook's `leak_check_*` variables, including `leak_check_command_scripts` for scripts the cases' rules call with `msiExecCmd`. The results file ends in the cases file's name. `leak-check/exec_cmd_cases.yml` reproduces a leak in `msiExecCmd`, described at the top of that file.
* `--irods-version <version>` runs the provider on another iRODS release, such as 4.3.5 to compare against the default 4.3.1. It builds that version's provider image the first time it's needed and tags it with the version, so the default image stays. `testing/build` rebuilds it along with the default.

<!-- TODO: document test-plugin -->