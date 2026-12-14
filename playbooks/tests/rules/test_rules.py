#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# © 2025 The Arizona Board of Regents on behalf of The University of Arizona.
# For license information, see https://cyverse.org/license.

"""This is a library to support testing iRODS rule logic."""

import enum
from enum import Enum
from functools import cache
from os import environ, path
import pprint
import subprocess
from subprocess import CalledProcessError
from tempfile import NamedTemporaryFile
from typing import Any, List, Mapping, Optional, Tuple
from unittest import TestCase

from irods.access import iRODSAccess
from irods.message import RErrorStack
from irods.models import User
from irods.path import iRODSPath
from irods.rule import Rule
from irods.session import iRODSSession
from paramiko import AutoAddPolicy, SSHClient
from scp import SCPClient


_IRODS_HOST = environ.get("IRODS_HOST", "localhost")
_IRODS_PORT = int(environ.get("IRODS_PORT", 1247))
_IRODS_ZONE_NAME = environ.get("IRODS_ZONE_NAME", "tempZone")
_IRODS_USER_NAME = environ.get("IRODS_USER_NAME", "anonymous")

IRODS_PASSWORD = environ.get("IRODS_PASSWORD", "")


_Setup = False  # pylint: disable=invalid-name


def setUpModule():  # pylint: disable=invalid-name
    """Prepares the testing env for testing"""
    global _Setup  # pylint: disable=global-statement
    _init_rods_sess()
    _place_mocks()
    clear_rods_log()
    _Setup = True


def tearDownModule():  # pylint: disable=invalid-name
    """Restores the testing env for testing"""
    global _Setup  # pylint: disable=global-statement
    _Setup = False
    _remove_mocks()


@cache
def irods_release_before(release: Tuple[int, int, int]) -> bool:
    """Returns whether the iRODS server under test runs a release earlier than the given one"""
    with iRODSSession(
        host=_IRODS_HOST,
        port=_IRODS_PORT,
        zone=_IRODS_ZONE_NAME,
        user=_IRODS_USER_NAME,
        password=IRODS_PASSWORD
    ) as sess:
        return sess.server_version < release


def clear_rods_log():
    """Deletes the contents of the iRODS test log"""
    with _connect_ssh() as ssh:
        _, stdout, _ = ssh.exec_command(
            'truncate --size=0 /var/lib/irods/log/test_mode_output.log')

        if stdout.channel.recv_exit_status() != 0:
            raise RuntimeError("Failed to clear the rodsLog")


def _init_rods_sess():
    subprocess.run(
        'iinit',
        stdout=subprocess.PIPE,
        shell=True,
        check=True,
        input=f"{IRODS_PASSWORD}",
        encoding='utf-8')


def _place_mocks():
    with _connect_ssh() as ssh:
        with _connect_scp(ssh) as scp:
            mock_path = path.join(path.dirname(__file__), 'mocks/amqp-topic-send')
            scp.put(mock_path, '/var/lib/irods/msiExecCmd_bin')


def _remove_mocks():
    with _connect_ssh() as ssh:
        with _connect_scp(ssh) as scp:
            orig_path = path.join(
                path.dirname(__file__),
                '../../files/irods/var/lib/irods/msiExecCmd_bin/amqp-topic-send')

            scp.put(orig_path, '/var/lib/irods/msiExecCmd_bin')


def _connect_scp(ssh: SSHClient) -> SCPClient:
    transport = ssh.get_transport()

    if transport:
        return SCPClient(transport)

    raise RuntimeError("Could not get ssh transport")


def _connect_ssh() -> SSHClient:
    ssh = SSHClient()
    ssh.set_missing_host_key_policy(AutoAddPolicy())
    ssh.connect(_IRODS_HOST, password='')
    return ssh


class IrodsType(Enum):
    """This class encodes values as a given iRODS type for passing to an iRODS rule."""

    NONE = enum.auto()
    BOOLEAN = enum.auto()
    INTEGER = enum.auto()
    KEY_VAL_PAIR = enum.auto()
    LIST_STRING = enum.auto()
    PATH = enum.auto()
    STRING = enum.auto()
    TUPLE_STRING_STRING = enum.auto()

    def format(self, value: Any) -> Optional[str]:
        """
        formats a value for iRODS rule base on its type

        Parameters:
            value  the value to format

        Returns:
            the formatted value
        """
        if value is None or self == IrodsType.NONE:
            return None
        if self == IrodsType.BOOLEAN:
            return str(value).lower()
        if self == IrodsType.INTEGER:
            return str(value)
        if self == IrodsType.KEY_VAL_PAIR:
            return "++++".join([key + "=" + value[key] for key in value])
        if self == IrodsType.LIST_STRING:
            return 'list(' + ','.join(map(IrodsType._fmt_str, value)) + ')'
        if self == IrodsType.PATH:
            return str(value)
        if self == IrodsType.STRING:
            return IrodsType._fmt_str(value)
        if self == IrodsType.TUPLE_STRING_STRING:
            return '(' + IrodsType._fmt_str(value[0]) + ',' + IrodsType._fmt_str(value[1]) + ')'
        return None

    @staticmethod
    def _fmt_str(value: str) -> str:
        return f'"{value}"'

    def restore(self, fmt_val: Optional[str]) -> Any:
        """recovers an iRODS value from a string"""
        if fmt_val is None or self == IrodsType.NONE:
            return None
        if self == IrodsType.BOOLEAN:
            return IrodsType._restore_boolean(fmt_val)
        if self == IrodsType.INTEGER:
            return int(fmt_val)
        if self == IrodsType.KEY_VAL_PAIR:
            return IrodsType._restore_key_val_pair(fmt_val)
        if self == IrodsType.LIST_STRING:
            return IrodsType._restore_list_str(fmt_val)
        if self == IrodsType.PATH:
            return fmt_val
        if self == IrodsType.STRING:
            return IrodsType._restore_str(fmt_val)
        if self == IrodsType.TUPLE_STRING_STRING:
            return IrodsType._restore_tuple_str_str(fmt_val)
        return None

    @staticmethod
    def _restore_boolean(fmt_val: str) -> bool:
        if fmt_val.lower() == "true":
            return True
        else:
            return False

    @staticmethod
    def _restore_key_val_pair(fmt_val: str) -> Mapping[str, str]:
        res = {}
        for kv in fmt_val.split("++++"):
            k, v = kv.split("=", 1)
            res[k] = v
        return res

    @staticmethod
    def _restore_list_str(fmt_val: str) -> list[str]:
        value = []
        for str_val in fmt_val.removeprefix("list(").removesuffix(")").split(','):
            value.append(IrodsType._restore_str(str_val.strip(' ')))
        return value

    @staticmethod
    def _restore_str(fmt_val: str) -> str:
        return fmt_val.strip("'\"")

    @staticmethod
    def _restore_tuple_str_str(fmt_val: str) -> tuple[str, str]:
        elmts = fmt_val.removeprefix("(").removesuffix(")").split(",")
        return (IrodsType._restore_str(elmts[0]), IrodsType._restore_str(elmts[1]))


class IrodsVal:
    """This holds a value to pass into an iRODS rule."""

    @staticmethod
    def none() -> "IrodsVal":
        """
        Construct an empty result

        Return:
            An IrodsVal of type IrodsType.NONE
        """
        return IrodsVal(IrodsType.NONE, None)

    @staticmethod
    def boolean(val: bool) -> "IrodsVal":
        """
        Construct an iRODS Boolean.

        Parameters:
            val  a Boolean value

        Return:
            An IrodsVal of type IrodsType.BOOLEAN
        """
        return IrodsVal(IrodsType.BOOLEAN, val)

    @staticmethod
    def integer(val: int) -> "IrodsVal":
        """
        Construct an iRODS integer.

        Parameters:
            val  an integer

        Return:
            An IrodsVal of type IrodsType.INTEGER
        """
        return IrodsVal(IrodsType.INTEGER, val)

    @staticmethod
    def key_val_pair(val: Mapping[str, str]) -> "IrodsVal":
        """
        Construct an iRODS key value pair mapping.

        Parameters:
            val  an dictionary

        Return:
            An IrodsVal of type IrodsType.KEY_VAL_PAIR
        """
        return IrodsVal(IrodsType.KEY_VAL_PAIR, val)

    @staticmethod
    def list_string(val: list[str]) -> "IrodsVal":
        """
        Construct an iRODS list of strings

        Parameters:
            val  the python list of strings to convert

        Returns
            an IrodsVal of type IrodsType.LIST_STRING
        """
        return IrodsVal(IrodsType.LIST_STRING, val)

    @staticmethod
    def path(irods_path: str) -> "IrodsVal":
        """
        Construct an iRODS path.

        Parameters:
            irods_path  the value of the path to construct

        Return:
            An IrodsVal of type IrodsType.PATH
        """
        return IrodsVal(IrodsType.PATH, irods_path)

    @staticmethod
    def string(val: str) -> "IrodsVal":
        """
        Construct an iRODS string.

        Parameters:
            val  the value of the string to construct

        Return:
            An IrodsVal of type IrodsType.STRING
        """
        return IrodsVal(IrodsType.STRING, val)

    @staticmethod
    def tuple_string_string(val: tuple[str, str]) -> "IrodsVal":
        """
        Construct and iRODS tuple of two strings

        Parameters:
            val  the tuple value

        Return:
            an IrodsVal of type IrodsType.TUPLE_STRING_STRING
        """
        return IrodsVal(IrodsType.TUPLE_STRING_STRING, val)

    def __init__(
        self, irods_type,
        val: Optional[bool | int | str | list[str] | tuple[str, str] | Mapping[str, str]]
    ):
        self._type = irods_type
        self._irods_val = irods_type.format(val)

    def __eq__(self, other):
        return self.type == other.type and self._irods_val == other._irods_val

    def __repr__(self):
        return self._irods_val

    def __str__(self):
        return self._irods_val

    @property
    def type(self) -> IrodsType:
        """The iRODS type of the value"""
        return self._type

    @property
    def val(self) -> Optional[bool | int | str | list[str] | tuple[str, str] | Mapping[str, str]]:
        """The value expressed as a Python type"""
        return self._type.restore(self._irods_val)


class RuleExecFailure(Exception):
    """Indicates that an iRODS rule failed"""

    def __init__(self, resp_code: int, msg: str):
        self._resp_code = resp_code
        self._msg = msg

    def __str__(self):
        return self._msg

    def resp_code(self) -> int:
        """Return the response code of the rule that failed"""
        return self._resp_code


def unimplemented(test_case):
    """This decorator marks an test case as not being implemented. All tests will be skipped."""

    @classmethod
    def do_nothing(_):
        pass

    setattr(test_case, 'setUpClass', do_nothing)
    setattr(test_case, 'tearDownClass', do_nothing)
    setattr(test_case, 'setUp', do_nothing)
    setattr(test_case, 'tearDown', do_nothing)

    for attr in dir(test_case):
        if attr.startswith("test_"):
            delattr(test_case, attr)

    return test_case


class IrodsTestCase(TestCase):
    """This is a base class for all iRODS rule unit tests."""

    @staticmethod
    def prep_path(irods_path: str) -> Tuple[IrodsVal, IrodsVal]:
        """
        This creates a pair of encoding for a path, one as an iRODS path type, and one as a iRODS
        string type.

        Args:
            irods_path  the path to encode

        Returns:
            A tuple containing the two encodings.
        """
        return (IrodsVal.path(irods_path), IrodsVal.string(irods_path))

    def __init__(self, methodName: str = "runTest") -> None:
        super().__init__(methodName)
        self._irods = None
        self._ssh = None
        self._scp = None

    def tearDown(self):
        if self._scp:
            self._scp.close()
        if self._ssh:
            self._ssh.close()
        if self._irods:
            self._irods.cleanup()
        super().tearDown()

    @property
    def irods(self) -> iRODSSession:
        """provides access to an open iRODS session"""
        if not self._irods:
            self._irods = iRODSSession(
                host=_IRODS_HOST,
                port=_IRODS_PORT,
                zone=_IRODS_ZONE_NAME,
                user=_IRODS_USER_NAME,
                password=IRODS_PASSWORD)
        return self._irods

    def close_irods(self):
        """Closes the current iRODS session"""
        if self._irods:
            self.irods.cleanup()
            self._irods = None

    @property
    def scp(self) -> SCPClient:
        """provides access to an open SCP session"""
        if not self._scp:
            self._scp = _connect_scp(self.ssh)
        return self._scp

    @property
    def ssh(self) -> SSHClient:
        """provides access to an open SSH session"""
        if not self._ssh:
            self._ssh = _connect_ssh()
        return self._ssh

    def ensure_coll_absent(self, coll_path: str | iRODSPath) -> None:
        """
        Ensures that a collection is not in iRODS

        Parameters:
            coll_path  the absolute path to the collection
        """
        if self.irods.collections.exists(coll_path):
            self.irods.collections.remove(coll_path, force=True)

    def ensure_obj_absent(self, obj_path: iRODSPath | str) -> None:
        """
        Ensures that a data object is not in iRODS

        Parameters:
            obj_path  the absolute path to the data object
        """
        if self.irods.data_objects.exists(obj_path):
            self.irods.acls.set(iRODSAccess('own', obj_path, 'rods'), admin=True)
            self.irods.data_objects.unlink(obj_path, force=True)

    def ensure_user_absent(self, username: str) -> None:
        """Ensures that there is no user with username"""
        result = self.irods.query().count(User.id).filter(User.name == username).one()
        if int(result[User.id]) > 0:
            self.irods.users.remove(username)

    def ensure_user_exists(
        self, username: str, user_type: str = 'rodsuser', password: Optional[str] = None
    ) -> None:
        """Ensures that a user exists"""
        result = self.irods.query().count(User.id).filter(User.name == username).one()
        if int(result[User.id]) == 0:
            if password is None:
                self.irods.users.create(username, user_type)
            else:
                self.irods.users.create_with_password(username, password)

    def put_empty(self, irods_path: str) -> bool:
        """Create an empty file and upload to iRODS using iput"""
        with NamedTemporaryFile() as file:
            try:
                subprocess.run(f"iput '{file.name}' '{irods_path}'", shell=True, check=True)
            except CalledProcessError:
                return False
            return True

    def run_on_server(self, cmd: str) -> None:
        """
        Runs a shell command on the catalog service provider and waits for it to finish.

        Parameters:
            cmd  the command to run

        Raises:
            RuntimeError  if the command exits nonzero
        """
        _, stdout, stderr = self.ssh.exec_command(cmd)
        status = stdout.channel.recv_exit_status()
        if status != 0:
            raise RuntimeError(
                f"{cmd} exited with {status} on the catalog service provider"
                f" ({stderr.read().decode().strip()})")

    def make_proj_resc_default(self, proj: str) -> None:
        """
        Backs up a project's env rule base, then makes the project's resource the default one.

        Parameters:
            proj  the project's rule base prefix, e.g., avra

        Raises:
            RuntimeError  if the env rule base couldn't be edited, after restoring it
        """
        env = f'/etc/irods/{proj}-env.re'
        self.scp.get(env, f'/tmp/{proj}-env.re')
        try:
            # sed exits 0 even when nothing matches, so grep confirms the edit happened.
            try:
                self.run_on_server(
                    f"sed --in-place 's/{proj}_RESC = .*/{proj}_RESC = cyverse_DEFAULT_RESC/' {env}"
                    f" && grep --quiet --line-regexp '{proj}_RESC = cyverse_DEFAULT_RESC' {env}")
            except RuntimeError as e:
                raise RuntimeError(
                    f"Failed to set {proj}_RESC to cyverse_DEFAULT_RESC in {env}. This usually"
                    f" means {env} no longer defines it as '{proj}_RESC = ...', or the SSH user"
                    " can't write to /etc/irods on the catalog service provider."
                ) from e
            self.reload_rules()
        except Exception:
            # unittest skips tearDown when setUp fails, so put the original file back here.
            self.restore_proj_env(proj)
            raise

    def restore_proj_env(self, proj: str) -> None:
        """
        Restores a project's env rule base backed up by make_proj_resc_default.

        Parameters:
            proj  the project's rule base prefix, e.g., avra
        """
        self.update_rulebase([(f'{proj}-env.re', f'/tmp/{proj}-env.re')])

    def reload_rules(self) -> None:
        """Reloads the iRODS rule engine."""
        if self._irods:
            self._irods.cleanup()
            self._irods = None
        _, stdout, stderr = self.ssh.exec_command("touch /etc/irods/core.re")
        # Wait, or the next agent can start before the touch and keep the cached rules.
        status = stdout.channel.recv_exit_status()
        if status != 0:
            raise RuntimeError(
                f"Failed to reload the rules: touch /etc/irods/core.re exited with {status}"
                f" ({stderr.read().decode().strip()}). This usually means the SSH user can't"
                " write to /etc/irods on the catalog service provider."
            )

    def update_rulebase(self, rulebases: List[Tuple[str, str]]) -> None:
        """
        Updates a rulebase on the iRODS server.

        Parameters:
            rulebases  a list of tuples of rulebases to updated and the paths to their local files
                relative to this module
        """
        for (rulebase, local_path) in rulebases:
            abs_local_path = path.join(path.dirname(__file__), local_path)
            self.scp.put(abs_local_path, f'/etc/irods/{rulebase}')
        self.reload_rules()

    def fn_test(self, fn: str, args: List[IrodsVal], exp_res: IrodsVal) -> None:
        """
        Tests an iRODS rule function.

        Parameters:
            fn       the iRODS rule function under test
            args     the list of input parameters to pass to the function
            exp_res  the expected result of the function call
        """
        setup_lines = []
        fn_args = []
        for i, arg in enumerate(args):
            if arg.type == IrodsType.KEY_VAL_PAIR:
                var = f"*_kvp{i}"
                kvp_str = repr(arg).replace("++++", "%")
                setup_lines.append(f'msiString2KeyValPair("{kvp_str}", {var});')
                fn_args.append(var)
            else:
                fn_args.append(repr(arg))
        setup = "\n".join(setup_lines)
        irods_fn = f"*resp = {fn}({', '.join(fn_args)});"
        if exp_res.type == IrodsType.LIST_STRING:
            irods_res_fmt = """
                *res = "";
                foreach (*e in *resp)  {
                    if (strlen(*res) > 0) {
                        *res = *res ++ ", ";
                    }
                    *res = *res ++ "'*e'";
                }
                *res = "list(" ++ *res ++ ")";
            """
        elif exp_res.type == IrodsType.TUPLE_STRING_STRING:
            irods_res_fmt = """
                (*f, *s) = *resp;
                *res = "('*f','*s')";
            """
        else:
            irods_res_fmt = "*res = *resp;"
        rule_src = f"""
            {setup}
            {irods_fn}
            {irods_res_fmt}
            writeLine('stdout', *res);
        """
        try:
            act_res = self.exec_rule(self.mk_rule(rule_src), exp_res.type)
            self.assertEqual(act_res, exp_res)
        except RuleExecFailure as e:
            self.fail(repr(e))

    def mk_rule(self, logic: str) -> Rule:
        """
        Creates an iRODS rule object

        Parameters:
            logic  the iRODS rule language logic defining the rule

        Returns:
            the rule object
        """
        return Rule(
            session=self.irods,
            instance_name='irods_rule_engine_plugin-irods_rule_language-instance',
            body=logic,
            output='ruleExecOut')

    def exec_rule(self, rule: Rule, res_type: IrodsType) -> IrodsVal:
        """
        Executes a rule.

        Parameters:
            rule      the rule to execute
            res_type  the type of iRODS value the rule returns.

        Returns:
            the result returned by the rule
        """
        output = rule.execute(r_error=(r_errs := RErrorStack()))
        if r_errs:
            raise RuleExecFailure(r_errs[-1].status, pprint.pformat([vars(r) for r in r_errs]))
        if not output or len(output.MsParam_PI) == 0:
            return IrodsVal.none()
        err_buf = output.MsParam_PI[0].inOutStruct.stderrBuf.buf
        if err_buf:
            raise RuleExecFailure(-1, err_buf.rstrip(b'\0').decode('utf-8'))
        buf = output.MsParam_PI[0].inOutStruct.stdoutBuf.buf
        return IrodsVal(res_type, res_type.restore(buf.rstrip(b'\0').decode('utf-8').rstrip('\n')))

    def clear_delay_queue(self):
        """Removes all rules from the delayed execution queue"""
        subprocess.run(
            f"echo '{IRODS_PASSWORD}' | iqdel -a",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=True,
            check=True,
            encoding='utf-8')

    def tail_rods_log(self, num_lines: int = 0) -> list[str]:
        """
        Reads the last part of the rodsLog on the connected iRODS server.

        Parameters:
            num_lines  the number of lines to read

        Returns:
            the last num_lines of the log file
        """
        if num_lines <= 0:
            lines = "+1"
        else:
            lines = f"{num_lines}"
        _, stdout, _ = self.ssh.exec_command(
            f'tail --lines={lines} /var/lib/irods/log/test_mode_output.log')
        return stdout.read().decode().splitlines()
