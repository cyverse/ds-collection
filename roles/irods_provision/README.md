# cyverse.ds.irods_provision

This role installs an iRODS server's packages and creates its service account. It doesn't configure or start the server; `cyverse.ds.irods_cfg` does that.

It does the following.

* It installs the iRODS package repository and its signing key.
* It locks the iRODS packages to `irods_provision_version`, removing locks for other releases.
* It installs irods-server, the iCommands, the S3 resource plugin, and, before iRODS 4.3.2, the NetCDF modules. From 4.3.2 on, it removes the NetCDF modules, since they would block an upgrade.
* From 4.3.2 on, it installs chkconfig, which irods-server requires, first moving any init scripts an older irods-server left in an `/etc/init.d` directory.
* It creates the service group and account.

Given a later `irods_provision_version`, it upgrades the installed packages.

## Requirements

An EL 8 or 9 host with iRODS 4.3 packages available and the dnf versionlock plugin installed. The role fails on any other OS family. Native iRODS servers no longer run on Ubuntu; `irods_resource_container.yml` runs Ubuntu resource servers in containers. The molecule scenarios test it with 4.3.1 and 4.3.4.

## Role Variables

None of them are required.

Variable                               | Default                                | Comment
-------------------------------------- | -------------------------------------- | -------
`irods_provision_restart_allowed`      | false                                  | whether the role may restart a running iRODS server when a package change requires it
`irods_provision_service_account_name` | irods                                  | the system account that runs iRODS
`irods_provision_service_group_name`   | `irods_provision_service_account_name` | the system group of the service account
`irods_provision_test_log`             | false                                  | whether a restart logs iRODS's output for testing
`irods_provision_version`              | 4.3.1                                  | the iRODS release to install

## Restarting iRODS

Adding or removing the NetCDF modules or the S3 resource plugin notifies the `irods_provision restart iRODS` handler topic. Installing or upgrading irods-server doesn't, since an upgrade is expected to stop the server first. The role's own handler restarts a running server only when `irods_provision_restart_allowed` is true. A play that needs to restart servers in a particular order, such as stopping catalog service consumers before restarting the providers, can leave the flag false and add its own handler that listens on the topic.

## Example Playbook

```yaml
- hosts: irods
  become: true
  roles:
    - role: cyverse.ds.irods_provision
      vars:
        irods_provision_version: 4.3.4
```
