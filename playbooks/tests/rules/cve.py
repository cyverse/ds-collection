#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# © 2025 The Arizona Board of Regents on behalf of The University of Arizona.
# For license information, see https://cyverse.org/license.

"""Tests of cve.re rule logic."""

from os import defpath, environ, path
from pathlib import Path
import subprocess
import tarfile
import tempfile
from tempfile import NamedTemporaryFile
import time
import unittest

from irods.access import iRODSAccess
from irods import api_number
from irods.column import Like
from irods.data_object import iRODSDataObject
from irods.exception import (
    CAT_NO_ACCESS_PERMISSION, CATALOG_ALREADY_HAS_ITEM_BY_THAT_NAME, CUT_ACTION_PROCESSED_ERR,
    SYS_NOT_ALLOWED)
from irods.message import (
    GenQueryResponse, GenQueryResponseColumn, IntegerProperty, iRODSMessage, LongProperty, Message,
    RodsHostAddress, StringProperty, StringStringMap, SubmessageProperty, UserAdminRequest)
from irods.models import Group, RuleExec
from irods.path import iRODSPath
from irods.session import iRODSSession
from paramiko import AutoAddPolicy, SSHClient

import test_rules
from test_rules import IrodsTestCase, IrodsType, IrodsVal


def setUpModule():  # pylint: disable=invalid-name
    """Set up main module"""
    test_rules.setUpModule()


def tearDownModule():  # pylint: disable=invalid-name

    """Tear down main module"""
    test_rules.tearDownModule()


class _CveTest(IrodsTestCase):

    def __init__(self, methodName) -> None:
        super().__init__(methodName)
        self._test_data = None

    def setUp(self):
        super().setUp()
        self._test_data = iRODSPath(self.irods.zone, "home", self.irods.username, "test_data")

    @property
    def test_data(self) -> iRODSPath:
        """Return the test data path."""
        return self._test_data  # type: ignore

    def ensure_test_data_exists(self) -> iRODSDataObject:
        """Ensure that the test data object exists"""
        try:
            return self.irods.data_objects.create(self._test_data)
        except CATALOG_ALREADY_HAS_ITEM_BY_THAT_NAME:
            return self.irods.data_objects.get(self._test_data)


class _TarTest(_CveTest):

    def __init__(self, methodName: str) -> None:
        super().__init__(methodName)
        self._tar_file = Path(tempfile.gettempdir()) / '_TarTest.tar'

    def tearDown(self):
        self.ensure_obj_absent(self.test_data)
        super().tearDown()

    def mk_safe_tar(self) -> iRODSPath:
        """Create a safe tar file"""
        try:
            with NamedTemporaryFile() as file, tarfile.open(self._tar_file, "w") as tar:
                tar.add(file.name)
            self.irods.data_objects.put(self._tar_file, self.test_data)
        finally:
            self._tar_file.unlink(missing_ok=True)
        return self.test_data

    def mk_unsafe_tar(self) -> iRODSPath:
        """Create an unsafe tar file"""
        msiexeccmd_bin = Path('/var/lib/irods/msiExecCmd_bin')
        created_dir = not msiexeccmd_bin.exists()
        msiexeccmd_bin.mkdir(exist_ok=True)
        file = msiexeccmd_bin.joinpath("TestIsUnsafeTar")
        try:
            file.touch()
            subprocess.run(
                f"tar --absolute-names --create --file={self._tar_file} {file}",
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=True,
                check=True,
                encoding='utf-8')
            self.irods.data_objects.put(self._tar_file, self.test_data)
        finally:
            self._tar_file.unlink(missing_ok=True)
            file.unlink(missing_ok=True)
            if created_dir:
                msiexeccmd_bin.rmdir()
        return self.test_data


class MsisendmailTest(_CveTest):
    """Test the rule msiSendMail"""

    def test_log_msg(self):
        """
        Verify that an intercept message is logged when attempt is made to call the msiSendMail
        microservice.
        """
        rule = self.mk_rule("msiSendMail('', '', '')")
        self.exec_rule(rule, IrodsType.NONE)
        if 'intercepted msiSendMail call' not in self.tail_rods_log(1)[0]:
            self.fail()


class MsiservermonperfTest(_CveTest):
    """Test the rule msiServerMonPerf"""

    def test_log_msg(self):
        """
        Verify that an intercept message is logged when an attempt is made to call msiServerMonPerf
        microservice
        """
        rule = self.mk_rule("msiServerMonPerf('', '')")
        self.exec_rule(rule, IrodsType.NONE)
        if 'intercepted msiServerMonPerf call' not in self.tail_rods_log(1)[0]:
            self.fail()


class MsitarfileextractTest(_TarTest):
    """Test the rule msiTarFileExtract"""

    def __init__(self, methodName: str) -> None:
        super().__init__(methodName)
        self._rc = None

    def setUp(self):
        super().setUp()
        obj_path = self.mk_safe_tar()
        test_rules.clear_rods_log()
        rule = f"""
            *ec = errorcode(msiTarFileExtract('{obj_path}', '', '', *_));
            writeLine('stdout', '*ec');
        """
        self._rc = self.exec_rule(self.mk_rule(rule), IrodsType.INTEGER)

    def test_fail(self):
        """Verify that the microservice failed"""
        self.assertEqual(self._rc, IrodsVal.integer(-169000))

    def test_log_msg(self):
        """Verify that a message was logged"""
        uz = f"{self.irods.username}#{self.irods.zone}"
        msg = f'msiTarFileExtract: prevented {uz} from extracting {self.test_data}'
        for line in self.tail_rods_log():
            if msg in line:
                return
        self.fail("Didn't log correct message")


class PepApiAuthResponsePreTest(_CveTest):
    """Tests of pep_api_auth_response_pre"""

    @classmethod
    def setUpClass(cls):
        test_rules.clear_rods_log()

    def _call(self, startup_user: str, startup_zone: str, auth_user: str, auth_zone) -> IrodsVal:
        rule = self.mk_rule(f"""
            *Comm.proxy_user_name = '{startup_user}';
            *Comm.proxy_rods_zone = '{startup_zone}';
            *Resp.username = '{auth_user}#{auth_zone}';
            *ec = errorcode(pep_api_auth_response_pre('', *Comm, *Resp));
            writeLine('stdout', '*ec');
        """)
        return self.exec_rule(rule, IrodsType.INTEGER)

    def test_allowed(self):
        """Verify that a matching user is accepted."""
        self.assertEqual(
            self._call(self.irods.username, self.irods.zone, self.irods.username, self.irods.zone),
            IrodsVal.integer(0),
        )

    def test_blocked_user(self):
        """Verify that a mismatched auth user is rejected."""
        ec = self._call(
            self.irods.username, self.irods.zone, 'not_' + self.irods.username, self.irods.zone)
        self.assertEqual(ec, IrodsVal.integer(-169000))

    def test_blocked_zone(self):
        """Verify that a mismatched auth user zone is rejected."""
        ec = self._call(
            self.irods.username, self.irods.zone, self.irods.username, 'not_' + self.irods.zone)
        self.assertEqual(ec, IrodsVal.integer(-169000))


class PepApiAuthenticatePreTest(_CveTest):
    """Tests of pep_api_authenticate_pre"""

    @classmethod
    def setUpClass(cls):
        test_rules.clear_rods_log()

    def _call(self, startup_user: str, startup_zone: str, auth_user: str, auth_zone: str):
        json_body = '{"user_name":"' + auth_user + '","zone_name":"' + auth_zone + '"}'
        rule = self.mk_rule(f"""
            *Comm.proxy_user_name = '{startup_user}';
            *Comm.proxy_rods_zone = '{startup_zone}';
            *Req.buf = '{json_body}';
            *ec = errorcode(pep_api_authenticate_pre('', *Comm, *Req, *Resp));
            writeLine('stdout', '*ec');
        """)
        return self.exec_rule(rule, IrodsType.INTEGER)

    def test_allowed(self):
        """Verify that a matching startup proxy and auth identity are accepted."""
        self.assertEqual(
            self._call(self.irods.username, self.irods.zone, self.irods.username, self.irods.zone),
            IrodsVal.integer(0),
        )

    def test_blocked(self):
        """Verify that mismatched startup user or zone is rejected."""
        ec = self._call(
            self.irods.username, self.irods.zone, 'not_' + self.irods.username, self.irods.zone)
        self.assertEqual(ec, IrodsVal.integer(-169000))

    def test_log_msg(self):
        """Verify that the PEP writes the expected log message."""
        self._call(
            self.irods.username, self.irods.zone, 'not_' + self.irods.username, self.irods.zone)
        msg = (
            f'pep_api_authenticate_pre: startup_proxy[{self.irods.username}#{self.irods.zone}] '
            f'does not match auth_user[not_{self.irods.username}#{self.irods.zone}] - DENIED '
            '(AN 110000)'
        )
        for line in self.tail_rods_log():
            if msg in line:
                return
        self.fail("Didn't log correct message")


class PepApiBulkDataObjReg(IrodsTestCase):
    """Tests of pep_api_bulk_data_obj_reg_pre"""

    def __init__(self, methodName: str) -> None:
        super().__init__(methodName)
        self._result = None

    def setUp(self) -> None:
        super().setUp()
        sql_res = [GenQueryResponseColumn(attriInx=0, reslen=0, value=[]) for _ in range(50)]
        msg = GenQueryResponse(
            rowCnt=0, attriCnt=0, continueInx=0, totalRowCount=0, SqlResult_PI=sql_res)
        req = iRODSMessage(
            "RODS_API_REQ", msg=msg, int_info=api_number.api_number["BULK_DATA_OBJ_REG_AN"])  # type: ignore # noqa: E501 # pylint: disable=line-too-long
        with self.irods.pool.get_connection() as conn:  # type: ignore
            conn.send(req)
            try:
                conn.recv()
                self.fail("rcBulkDataObjReg was allowed")
            except SYS_NOT_ALLOWED as e:
                self._result = e

    def test_blocked(self):
        """Verify that no one can call rcBulkDataObjReg."""
        self.assertIsInstance(self._result, SYS_NOT_ALLOWED, "rcBulkDataObjReg was allowed")

    def test_log_msg(self):
        """Verify that a message was logged"""
        msg = (
            f'pep_api_bulk_data_obj_reg_pre: prevented [{self.irods.username}#{self.irods.zone}]'
            ' from bulk registering files'
        )
        for line in self.tail_rods_log():
            if msg in line:
                return
        self.fail("Didn't log correct message")


class PepApiDataObjCopyPreTestP(_CveTest):
    """Test pep_api_data_obj_copy_pre with -p option"""

    @classmethod
    def setUpClass(cls):
        test_rules.clear_rods_log()

    def __init__(self, method: str):
        super().__init__(method)
        self._copy_data_path = "/testing/home/rods/test_data_copy"
        self._icp_exit_status = None

    def setUp(self):
        super().setUp()
        self.ensure_test_data_exists()
        self.ensure_obj_absent(self._copy_data_path)
        self.update_rulebase([('cyverse_core.re', 'mocks/cyverse_core.re')])
        _, _, stderr = self.ssh.exec_command(
            f'sudo --login --user=irods'
            f' icp -p /var/lib/irods/test_data {self.test_data} {self._copy_data_path}')
        self._icp_exit_status = stderr.channel.recv_exit_status()

    def tearDown(self):
        self.update_rulebase([('cyverse_core.re', '../../files/irods/etc/irods/cyverse_core.re')])
        self.ensure_obj_absent(self._copy_data_path)
        self.ensure_obj_absent(self.test_data)
        super().tearDown()

    def test_no_copy(self):
        """Verify that no copy was made"""
        if self.irods.data_objects.exists(self._copy_data_path):
            self.fail("The file was copied when it shouldn't have been")

    def test_copy_failed(self):
        """Verify that a copy command failed"""
        if self._icp_exit_status == 0:
            self.fail("copy succeeded instead of failed")

    def test_cyversecore_not_called(self):
        """Verify that the cyverse_core.re version of the PEP is not called"""
        for line in self.tail_rods_log():
            if 'cyverse_core: pep_api_data_obj_copy_pre' in line:
                self.fail('cyverse_core version called')


class PepApiDataObjCopyPreTestNoP(_CveTest):
    """Test pep_api_data_obj_copy_pre without -p option"""

    @classmethod
    def setUpClass(cls):
        test_rules.clear_rods_log()

    def __init__(self, method: str):
        super().__init__(method)
        self._copy_data_path = "/testing/home/rods/test_data_copy"
        self._icp_exit_status = None

    def setUp(self):
        super().setUp()
        self.ensure_test_data_exists()
        self.ensure_obj_absent(self._copy_data_path)
        self.update_rulebase([('cyverse_core.re', 'mocks/cyverse_core.re')])
        _, _, stderr = self.ssh.exec_command(
            f'sudo --login --user=irods icp {self.test_data} {self._copy_data_path}')
        self._icp_exit_status = stderr.channel.recv_exit_status()

    def tearDown(self):
        self.update_rulebase([('cyverse_core.re', '../../files/irods/etc/irods/cyverse_core.re')])
        self.ensure_obj_absent(self.test_data)
        self.ensure_obj_absent(self._copy_data_path)
        super().tearDown()

    def test_copy_made(self):
        """Verify that a copy was made"""
        if not self.irods.data_objects.exists(self._copy_data_path):
            self.fail("The file wasn't copied")

    def test_copy_succeeded(self):
        """Verify that the copy command succeeded"""
        if self._icp_exit_status != 0:
            self.fail("copy failed")

    def test_cyversecore_called(self):
        """Verify that the cyverse_core.re version of the PEP is called"""
        for line in self.tail_rods_log():
            if 'cyverse_core: pep_api_data_obj_copy_pre' in line:
                return
        self.fail('cyverse_core version not called')


class PepApiDataObjPutPreTestP(_CveTest):
    """Test pep_api_data_obj_put_pre with -p option"""

    @classmethod
    def setUpClass(cls):
        test_rules.clear_rods_log()

    def __init__(self, method: str):
        super().__init__(method)
        self._iput_resp = None

    def setUp(self):
        super().setUp()
        self.update_rulebase([('cyverse_core.re', 'mocks/cyverse_core.re')])
        with NamedTemporaryFile() as file:
            iput = f"""
                echo '{test_rules.IRODS_PASSWORD}' \
                    | iput -p /var/lib/irods/tmp_file '{file.name}' '{self.test_data}'
            """
            resp = subprocess.run(
                iput,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=True,
                check=False,
                encoding='utf-8')
        self._iput_resp = resp.returncode

    def tearDown(self):
        self.update_rulebase([('cyverse_core.re', '../../files/irods/etc/irods/cyverse_core.re')])
        self.ensure_obj_absent(self.test_data)
        super().tearDown()

    @unittest.skipIf(
        test_rules.irods_release_before((4, 3, 4)),
        "pep_api_data_obj_put_pre has memory leak. Fixed in 4.3.4")
    def test_no_upload(self):
        """Verify that no upload happened"""
        if self.irods.data_objects.exists(self.test_data):
            self.fail("The file was uploaded when it shouldn't have been")

    @unittest.skipIf(
        test_rules.irods_release_before((4, 3, 4)),
        "pep_api_data_obj_put_pre has memory leak. Fixed in 4.3.4")
    def test_upload_failed(self):
        """Verify that the upload command failed"""
        if self._iput_resp == 0:
            self.fail("upload succeeded instead of failed")

    @unittest.skipIf(
        test_rules.irods_release_before((4, 3, 4)),
        "pep_api_data_obj_put_pre has memory leak. Fixed in 4.3.4")
    def test_cyversecore_not_called(self):
        """Verify that the cyverse_core.re version of the PEP is not called"""
        for line in self.tail_rods_log():
            if 'cyverse_core: pep_api_data_obj_put_pre' in line:
                self.fail('cyverse_core version called')


class PepApiDataObjPutPreTestNoP(_CveTest):
    """Test pep_api_data_obj_put_pre without -p option"""

    @classmethod
    def setUpClass(cls):
        test_rules.clear_rods_log()

    def __init__(self, method: str):
        super().__init__(method)
        self._uploaded = False

    def setUp(self):
        super().setUp()
        self.update_rulebase([('cyverse_core.re', 'mocks/cyverse_core.re')])
        self._uploaded = self.put_empty(self.test_data)

    def tearDown(self):
        self.update_rulebase([('cyverse_core.re', '../../files/irods/etc/irods/cyverse_core.re')])
        self.ensure_obj_absent(self.test_data)
        super().tearDown()

    def test_upload_exists(self):
        """Verify that the upload happened"""
        if not self.irods.data_objects.exists(self.test_data):
            self.fail("The file wasn't uploaded")

    def test_upload_succeeded(self):
        """Verify that the upload command succeeded"""
        if not self._uploaded:
            self.fail("upload failed")

    def test_cyversecore_called(self):
        """Verify that the cyverse_core.re version of the PEP is called"""
        for line in self.tail_rods_log():
            if 'cyverse_core: pep_api_data_obj_put_pre' in line:
                return
        self.fail("cyverse_core version wasn't called")


class TestDelVal(_CveTest):
    """Test _cve_DEL_VAL"""

    def test(self):
        """Verify that the delete value is correct"""
        self.fn_test('_cve_DEL_VAL', [], IrodsVal.integer(1130))


class TestDeleteAllowed(_CveTest):
    """Test _cve_delete_allowed"""

    def __init__(self, method: str):
        super().__init__(method)
        self._deleter_group = 'deleter_group'
        self._deleter_user = 'deleter_user'
        self._group_member = 'group_member'
        self._reader_user = 'reader'

    def setUp(self):
        super().setUp()
        result = self.irods.query().count(Group.id).filter(Group.name == self._deleter_group).one()
        if int(result[Group.id]) == 0:
            self.irods.groups.create(self._deleter_group)
        self.ensure_user_exists(self._deleter_user)
        self.ensure_user_exists(self._reader_user)
        self.ensure_user_exists(self._group_member)
        self.irods.groups.addmember(self._deleter_group, self._group_member)
        self.ensure_test_data_exists()
        self.irods.acls.set(iRODSAccess('read', self.test_data, self._reader_user))
        self.irods.acls.set(iRODSAccess('delete_object', self.test_data, self._deleter_user))
        self.irods.acls.set(iRODSAccess('delete_object', self.test_data, self._deleter_group))

    def tearDown(self):
        self.ensure_obj_absent(self.test_data)
        self.irods.users.remove(self._group_member)
        self.irods.users.remove(self._reader_user)
        self.irods.users.remove(self._deleter_user)
        self.irods.groups.remove(self._deleter_group)
        super().tearDown()

    def test_group_write(self):
        """
        Verify that a user that belongs to a group with write permission may delete a data object
        """
        self._call_cve_delete_allowed(self._group_member, True)

    def test_user_delete(self):
        """Verify that a user with delete_object permission may delete a data object"""
        self._call_cve_delete_allowed(self._deleter_user, True)

    def test_user_read(self):
        """Verify that a user with read permission is may not delete a data object"""
        self._call_cve_delete_allowed(self._reader_user, False)

    def _call_cve_delete_allowed(self, username, expected_result):
        for p in IrodsTestCase.prep_path(self.test_data):
            with self.subTest(p=p):
                self.fn_test(
                    '_cve_delete_allowed',
                    [IrodsVal.string(username), IrodsVal.string(self.irods.zone), p],
                    IrodsVal.boolean(expected_result))


class TestPepApiDataObjUnlinkPreRead(_CveTest):
    """Test pep_api_data_obj_unlink_pre prevents reader from deleting replica file"""

    @classmethod
    def setUpClass(cls):
        test_rules.clear_rods_log()

    def __init__(self, method: str):
        super().__init__(method)
        self._user = 'tester'
        self._replica_file = None
        self._deleted = None

    def setUp(self):
        super().setUp()
        self.ensure_user_exists(self._user, password='password')
        obj = self.ensure_test_data_exists()
        self._replica_file = obj.replicas[0]
        self.irods.acls.set(iRODSAccess('write', path.dirname(self.test_data), self._user))
        self.irods.acls.set(iRODSAccess('read', self.test_data, self._user))
        self.update_rulebase([('cyverse_core.re', 'mocks/cyverse_core.re')])
        with iRODSSession(
            host=self.irods.host,
            port=self.irods.port,
            zone=self.irods.zone,
            user=self._user,
            password='password',
        ) as user_sess:
            try:
                user_sess.data_objects.unlink(self.test_data, force=True)
                self._deleted = True
            except CAT_NO_ACCESS_PERMISSION:
                self._deleted = False
            except CUT_ACTION_PROCESSED_ERR:
                self._deleted = False

    def tearDown(self):
        self.update_rulebase([('cyverse_core.re', '../../files/irods/etc/irods/cyverse_core.re')])
        self.ensure_obj_absent(self.test_data)
        self.irods.users.remove(self._user)
        super().tearDown()

    def test_command_failed(self):
        """Verify that the command failed"""
        if self._deleted:
            self.fail("The command should have failed")

    def test_replica_file_exists(self):
        """Verify that a replica file is not removed"""
        if self._replica_file:
            resc = self.irods.resources.get(self._replica_file.resource_name)
            ssh = SSHClient()
            ssh.set_missing_host_key_policy(AutoAddPolicy())
            ssh.connect(resc.location, password='')  # pylint: disable=no-member  # type: ignore
            _, stdout, _ = ssh.exec_command(f"test -e '{self._replica_file.path}'")
            if stdout.channel.recv_exit_status() != 0:
                self.fail("replica was deleted")
            ssh.close()

    def test_cyversecore_not_called(self):
        """Verify that the cyverse_core.re version of the PEP is not called"""
        for line in self.tail_rods_log():
            if 'cyverse_core: pep_api_data_obj_unlink_pre' in line:
                self.fail('cyverse_core version called')


class TestPepApiDataObjUnlinkPreDelete(_CveTest):
    """Test pep_api_data_obj_unlink_pre allows deleter to delete replica file"""

    @classmethod
    def setUpClass(cls):
        test_rules.clear_rods_log()

    def __init__(self, method: str):
        super().__init__(method)
        self._user = 'tester'
        self._deleted = None

    def setUp(self):
        super().setUp()
        self.ensure_user_exists(self._user, password='password')
        obj = self.ensure_test_data_exists()
        self._replica_file = obj.replicas[0]
        self.irods.acls.set(iRODSAccess('write', path.dirname(self.test_data), self._user))
        self.irods.acls.set(iRODSAccess('delete_object', self.test_data, self._user))
        self.update_rulebase([('cyverse_core.re', 'mocks/cyverse_core.re')])
        with iRODSSession(
            host=self.irods.host,
            port=self.irods.port,
            zone=self.irods.zone,
            user=self._user,
            password='password',
        ) as user_sess:
            try:
                user_sess.data_objects.unlink(self.test_data, force=True)
                self._deleted = True
            except CAT_NO_ACCESS_PERMISSION:
                self._deleted = False

    def tearDown(self):
        self.update_rulebase([('cyverse_core.re', '../../files/irods/etc/irods/cyverse_core.re')])
        self.ensure_obj_absent(self.test_data)
        self.irods.users.remove(self._user)
        super().tearDown()

    def test_command_succeeded(self):
        """Verify that the command succeeded"""
        if self._deleted is not True:
            self.fail("The command should have succeeded")

    def test_obj_deleted(self):
        """Verify that data object deleted"""
        if self.irods.data_objects.exists(self.test_data):
            self.fail("the data object wasn't deleted")

    def test_cyversecore_called(self):
        """Verify that the cyverse_core.re version of the PEP is called"""
        for line in self.tail_rods_log():
            if 'cyverse_core: pep_api_data_obj_unlink_pre' in line:
                return
        self.fail('cyverse_core version not called')


class TestPepApiExecRuleExpression(IrodsTestCase):
    """Tests of pep_api_exec_rule_expression_pre"""

    # Since we don't use the Python Rule Engine Plugin, this test isn't
    # implemented.
    @unittest.skip("not implemented")
    def test_prevent_python_code_injection(self):
        """
        Verify that arbitrary Python code cannot be run by client in Python Rule
        Engine Plugin.
        """

    def test_allow_delay_exec(self):
        """Verify that delay rules still work"""
        self.clear_delay_queue()
        marker = "CVE_DELAY_EXECUTION_TEST"
        rule = self.mk_rule(f"delay('<PLUSET>0s</PLUSET>') {{writeLine('serverLog', '{marker}')}}")
        self.exec_rule(rule, IrodsType.NONE)
        while True:
            query = self.irods.query().count(RuleExec.id).filter(Like(RuleExec.name, f'%{marker}%'))
            if query.one()[RuleExec.id] == 0:
                break
            time.sleep(1)
        for line in self.tail_rods_log():
            if marker in line:
                return
        self.fail("rule was blocked")


class TestPepApiRegDataObjDirectConsumerPut(IrodsTestCase):
    """
    Tests of pep_api_reg_data_obj_pre when a file is uploaded directly to a
    catalog consumer
    """

    def test(self):
        """verify possible"""
        username = "user"
        password = "password"
        self.ensure_user_exists(username, password=password)
        obj_path = iRODSPath(self.irods.zone, "home", username, "obj")
        try:
            with NamedTemporaryFile() as file:
                csc_env = {
                    "IRODS_HOST": "dstesting-consumer_configured-1.dstesting_default",
                    "IRODS_PORT": "1247",
                    "IRODS_ZONE_NAME": self.irods.zone,
                    "IRODS_USER_NAME": username,
                    # Only PATH, since HOME would let iput read the tester's rods credentials
                    "PATH": environ.get("PATH", defpath),
                }
                resp = subprocess.run(
                    f"echo '{password}' | iput '{file.name}' '{obj_path}'",
                    env=csc_env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    shell=True,
                    check=False,
                    encoding='utf-8')
            if resp.returncode != 0:
                self.fail(f"iput to the catalog consumer failed: {resp.stderr}")
            if not self.irods.data_objects.exists(obj_path):
                self.fail("Put to catalog consumer was blocked")
        finally:
            self.ensure_obj_absent(obj_path)
            self.ensure_user_absent(username)


class _DataObjInfoMsg(Message):
    _name = 'DataObjInfo_PI'

    objPath = StringProperty()
    rescName = StringProperty()
    rescHier = StringProperty()
    dataType = StringProperty()
    dataSize = LongProperty()
    chksum = StringProperty()
    version = StringProperty()
    filePath = StringProperty()
    dataOwnerName = StringProperty()
    dataOwnerZone = StringProperty()
    replNum = IntegerProperty()
    replStatus = IntegerProperty()
    statusString = StringProperty()
    dataId = LongProperty()
    collId = LongProperty()
    dataMapId = IntegerProperty()
    dataComments = StringProperty()
    dataMode = StringProperty()
    dataExpiry = StringProperty()
    dataCreate = StringProperty()
    dataModify = StringProperty()
    dataAccess = StringProperty()
    dataAccessInx = IntegerProperty()
    writeFlag = IntegerProperty()
    destRescName = StringProperty()
    backupRescName = StringProperty()
    subPath = StringProperty()
    specColl = IntegerProperty()
    regUid = IntegerProperty()
    otherFlags = IntegerProperty()
    KeyValPair_PI = SubmessageProperty(StringStringMap)
    in_pdmo = StringProperty()
    next = IntegerProperty()
    rescId = LongProperty()


class TestPepApiRegDataObjClient(IrodsTestCase):
    """Verify that a normal user cannot directly call rcRegDataObj"""

    def __init__(self, methodName: str) -> None:
        super().__init__(methodName)
        self._username = 'reg_data_obj_test'
        self._password = 'password'
        self._obj_path = None
        self._repl_path = Path('/tmp/obj')
        self._result = None

    def setUp(self):
        super().setUp()
        self.ensure_user_exists(self._username, password=self._password)
        try:
            self._obj_path = iRODSPath(self.irods.zone, "home", self._username, "obj")
            with iRODSSession(
                host=self.irods.host,
                port=self.irods.port,
                zone=self.irods.zone,
                user=self._username,
                password=self._password,
            ) as user_session:
                data_obj_info = _DataObjInfoMsg(
                    objPath=self._obj_path,
                    rescName='',
                    rescHier='',
                    dataType='',
                    dataSize=0,
                    chksum='',
                    version='',
                    filePath=self._repl_path,
                    dataOwnerName=self._username,
                    dataOwnerZone=self.irods.zone,
                    replNum=0,
                    replStatus=0,
                    statusString='',
                    dataId=0,
                    collId=0,
                    dataMapId=0,
                    dataComments='',
                    dataMode='',
                    dataExpiry='',
                    dataCreate='',
                    dataModify='',
                    dataAccess='',
                    dataAccessInx=0,
                    writeFlag=0,
                    destRescName='',
                    backupRescName='',
                    subPath='',
                    specColl=0,
                    regUid=0,
                    otherFlags=0,
                    KeyValPair_PI=StringStringMap(),
                    in_pdmo='',
                    next=0,
                    rescId=0,
                )
                request = iRODSMessage(
                    'RODS_API_REQ',  # type: ignore
                    msg=data_obj_info,
                    int_info=api_number.api_number['REG_DATA_OBJ_AN'],
                )
                with user_session.pool.get_connection() as conn:  # type: ignore
                    conn.send(request)
                    conn.recv()
        except SYS_NOT_ALLOWED as error:
            self._result = error
        finally:
            self.ensure_user_absent(self._username)

    def test_blocked(self):
        """Verify that a normal user cannot call rcRegDataObj."""
        self.assertIsInstance(self._result, SYS_NOT_ALLOWED, 'rcRegDataObj was allowed')

    def test_log_msg(self):
        """Verify that the PEP writes the expected log message."""
        msg = (
            f'pep_api_reg_data_obj_pre: prevented [{self._username}#{self.irods.zone}] from'
            f' registering logical_path[{self._obj_path}] with physical_path[{self._repl_path}]'
        )
        for line in self.tail_rods_log():
            if msg in line:
                return
        self.fail("Didn't log correct message")


class _SpecCollMsg(Message):

    _name = "SpecColl_PI"

    collClass = IntegerProperty()
    type = IntegerProperty()
    collection = StringProperty()
    objPath = StringProperty()
    resource = StringProperty()
    rescHier = StringProperty()
    phyPath = StringProperty()
    cacheDir = StringProperty()
    cacheDirty = IntegerProperty()
    replNum = IntegerProperty()


class _StructFileOprInp(Message):

    _name = "StructFileOprInp_PI"

    addr = SubmessageProperty(RodsHostAddress)
    oprType = IntegerProperty()
    flags = IntegerProperty()
    specColl = SubmessageProperty(_SpecCollMsg)
    KeyValPair_PI = SubmessageProperty(StringStringMap)


class TestPepApiStructFileExtractPre(IrodsTestCase):
    """Tests of pep_api_struct_file_extract_pre"""

    def _mk_request(self):
        msg = _StructFileOprInp(
            addr=RodsHostAddress(hostAddr='', rodsZone='', port=0, dummyInt=0),
            oprType=0,
            flags=0,
            specColl=_SpecCollMsg(
                collClass=0,
                type=0,
                collection='',
                objPath='',
                resource='',
                rescHier='',
                phyPath='',
                cacheDir='',
                cacheDirty=0,
                replNum=0,
            ),
            KeyValPair_PI=StringStringMap(),
        )
        return iRODSMessage(
            'RODS_API_REQ',  # type: ignore
            msg=msg,
            int_info=api_number.api_number['STRUCT_FILE_EXTRACT_AN'],
        )

    def test_rodsadmin_allowed(self):
        """Verify that a rodsadmin can extract submitted files"""
        request = self._mk_request()
        with self.irods.pool.get_connection() as conn:  # type: ignore
            conn.send(request)
            try:
                conn.recv()
            except SYS_NOT_ALLOWED:
                self.fail('rcStructFileExtract was blocked for rodsadmin')
            except Exception:
                pass

    def test_rodsuser_blocked(self):
        """Verify that a rodsuser cannot extract submitted files"""
        username = 'struct_file_extract_test'
        password = 'password'
        self.ensure_user_exists(username, password=password)
        try:
            request = self._mk_request()
            with iRODSSession(
                host=self.irods.host,
                port=self.irods.port,
                zone=self.irods.zone,
                user=username,
                password=password,
            ) as user_session:
                with user_session.pool.get_connection() as conn:  # type: ignore
                    conn.send(request)
                    try:
                        conn.recv()
                        self.fail('rcStructFileExtract was allowed for rodsuser')
                    except SYS_NOT_ALLOWED:
                        pass
        finally:
            self.ensure_user_absent(username)


class _SubFile(Message):

    _name = "SubFile_PI"

    addr = SubmessageProperty(RodsHostAddress)
    subFilePath = StringProperty()
    mode = IntegerProperty()
    flags = IntegerProperty()
    offset = LongProperty()
    specColl = SubmessageProperty(_SpecCollMsg)


class TestPepApiSubStructFileGet(_TarTest):
    """Tests of pep_api_sub_struct_file_get_pre"""

    def __init__(self, methodName: str) -> None:
        super().__init__(methodName)
        self._mnt_coll_path = None
        self._result = None

    def setUp(self):
        super().setUp()
        tar_obj_path = self.mk_safe_tar()
        tar_repl = self.irods.data_objects.get(tar_obj_path).replicas[0]
        self._mnt_coll_path = iRODSPath(self.irods.zone, "home", self.irods.username, "mnt")
        self.irods.collections.create(self._mnt_coll_path)
        cmd = f"""
            echo '{test_rules.IRODS_PASSWORD}' | imcoll -m tar {tar_obj_path} {self._mnt_coll_path}
        """
        subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=True,
            check=True,
            encoding='utf-8',
        )
        sc = _SpecCollMsg(
            collClass=1,
            type=2,
            collection=self._mnt_coll_path,
            objPath=tar_obj_path,
            resource=tar_repl.resource_name,
            rescHier=tar_repl.resc_hier,
            phyPath=tar_repl.path,
            cacheDir=tar_repl.path + ".cacheDir0",
            cacheDirty=1,
            replNum=0,
        )
        sub = _SubFile(
            addr=RodsHostAddress(hostAddr="", rodsZone="", port=0, dummyInt=0),
            subFilePath=iRODSPath(self._mnt_coll_path, "..", "outside.txt"),
            mode=33261,
            flags=0,
            offset=0,
            specColl=sc,
        )
        with self.irods.pool.get_connection() as conn:  # type: ignore
            conn.send(iRODSMessage(
                "RODS_API_REQ",  # type: ignore
                msg=sub,
                int_info=api_number.api_number["SUB_STRUCT_FILE_GET_AN"]))
            try:
                conn.recv()
                self.fail("subfile download was allowed")
            except SYS_NOT_ALLOWED as error:
                self._result = error

    def tearDown(self):
        subprocess.run(
            f"echo '{test_rules.IRODS_PASSWORD}' | imcoll -U {self._mnt_coll_path}",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=True,
            check=True,
            encoding='utf-8',
        )
        self.irods.collections.remove(self._mnt_coll_path)
        super().tearDown()

    def test_blocked(self):
        """Verify that a user cannot download a subfile."""
        self.assertIsInstance(self._result, SYS_NOT_ALLOWED)

    def test_log_msg(self):
        """Verify that the PEP writes the expected log message."""
        msg = (
            f"pep_api_sub_struct_file_get_pre: prevented "
            f"[{self.irods.username}#{self.irods.zone}] from getting a subfile"
        )
        for line in self.tail_rods_log():
            if msg in line:
                return
        self.fail("Didn't log correct message")


class TestPepApiSubStructFilePut(_TarTest):
    """Tests of pep_api_sub_struct_file_put_pre"""

    def __init__(self, methodName: str) -> None:
        super().__init__(methodName)
        self._mnt_coll_path = None
        self._result = None

    def setUp(self):
        """Test it"""
        super().setUp()
        tar_obj_path = self.mk_safe_tar()
        tar_repl = self.irods.data_objects.get(tar_obj_path).replicas[0]
        self._mnt_coll_path = iRODSPath(self.irods.zone, "home", self.irods.username, "mnt")
        self.irods.collections.create(self._mnt_coll_path)
        cmd = f"""
            echo '{test_rules.IRODS_PASSWORD}' | imcoll -m tar {tar_obj_path} {self._mnt_coll_path}
        """
        subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=True,
            check=True,
            encoding='utf-8')
        sc = _SpecCollMsg(
            collClass=1,
            type=2,
            collection=self._mnt_coll_path,
            objPath=tar_obj_path,
            resource=tar_repl.resource_name,
            rescHier=tar_repl.resc_hier,
            phyPath=tar_repl.path,
            cacheDir=tar_repl.path+".cacheDir0",
            cacheDirty=1,
            replNum=0)
        sub = _SubFile(
            addr=RodsHostAddress(hostAddr="", rodsZone="", port=0, dummyInt=0),
            subFilePath=iRODSPath(self._mnt_coll_path, "..", "outside.txt"),
            mode=33261,
            flags=0,
            offset=0,
            specColl=sc)
        with self.irods.pool.get_connection() as conn:  # type: ignore
            conn.send(iRODSMessage("RODS_API_REQ", msg=sub, int_info=658, bs=b"PAYLOAD"))  # type: ignore # noqa: E501 # pylint: disable=line-too-long
            try:
                conn.recv()
            except SYS_NOT_ALLOWED as e:
                self._result = e

    def tearDown(self):
        subprocess.run(
            f"echo '{test_rules.IRODS_PASSWORD}' | imcoll -U {self._mnt_coll_path}",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=True,
            check=True,
            encoding='utf-8')
        self.irods.collections.remove(self._mnt_coll_path)
        super().tearDown()

    def test_fail(self):
        """Verify that the PEP rejects a subfile upload"""
        self.assertIsInstance(self._result, SYS_NOT_ALLOWED)

    def test_log_msg(self):
        """Verify that a message was logged"""
        msg = (
            f"pep_api_sub_struct_file_put_pre: prevented [{self.irods.username}#{self.irods.zone}]"
            " from putting a subfile"
        )
        for line in self.tail_rods_log():
            if msg in line:
                return
        self.fail("Didn't log correct message")


class TestPepDatabaseRegUserRe(_CveTest):
    """Tests of pep_database_reg_user_re_pre"""

    def setUp(self):
        super().setUp()
        self._target_name = "pep_db_reg_user_re_target"
        self.ensure_user_absent(self._target_name)

    def tearDown(self):
        self.ensure_user_absent(self._target_name)
        super().tearDown()

    def _mkgroup(self, user_type):
        request = iRODSMessage(
            "RODS_API_REQ",  # type: ignore[arg-type]
            msg=UserAdminRequest("mkgroup", self._target_name, user_type),
            int_info=api_number.api_number["USER_ADMIN_AN"])
        with self.irods.pool.get_connection() as conn:  # type: ignore
            conn.send(request)
            conn.recv()

    def test_create_rodsadmin(self):
        """Verify that the crafted USER_ADMIN_AN request cannot create a rodsadmin"""
        with self.assertRaises(SYS_NOT_ALLOWED):
            self._mkgroup("rodsadmin")

    def test_create_rodsgroup(self):
        """Verify that the crafted USER_ADMIN_AN request can create a rodsgroup"""
        self._mkgroup("rodsgroup")
        self.irods.groups.get(self._target_name)


if __name__ == "__main__":
    unittest.main()
