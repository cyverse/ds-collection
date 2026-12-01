#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# © 2025 The Arizona Board of Regents on behalf of The University of Arizona.
# For license information, see https://cyverse.org/license.

"""Tests of cyverse_core.re rule logic."""

from abc import ABC, abstractmethod
import os
import subprocess
import unittest

from irods.exception import (
    CAT_NO_ROWS_FOUND,
    CATALOG_ALREADY_HAS_ITEM_BY_THAT_NAME,
    FAIL_ACTION_ENCOUNTERED_ERR,
    GroupDoesNotExist,
    UserDoesNotExist,
)
from irods.path import iRODSPath

import test_rules
from test_rules import IrodsTestCase, IrodsType, IrodsVal


def setUpModule():  # pylint: disable=invalid-name
    """Set up the module."""
    test_rules.setUpModule()
    IrodsTestCase().update_rulebase([
        ('cyverse_encryption.re', 'mocks/cyverse_encryption.re'),
        ('cyverse_logic.re', 'mocks/cyverse_logic.re'),
        ('cyverse_repl.re', 'mocks/cyverse_repl.re'),
        ('cyverse_transfer_tracking.re', 'mocks/cyverse_transfer_tracking.re'),
        ('cyverse_trash.re', 'mocks/cyverse_trash.re'),
        ('coge.re', 'mocks/coge.re'),
    ])


def tearDownModule():  # pylint: disable=invalid-name
    """Tear down the module."""
    trans_track = (
        'cyverse_transfer_tracking.re', '../../files/irods/etc/irods/cyverse_transfer_tracking.re')
    IrodsTestCase().update_rulebase([
        ('coge.re', '../../files/irods/etc/irods/coge.re'),
        trans_track,
        ('cyverse_trash.re', '../../files/irods/etc/irods/cyverse_trash.re'),
        ('cyverse_repl.re', '../../files/irods/etc/irods/cyverse_repl.re'),
        ('cyverse_logic.re', '../../files/irods/etc/irods/cyverse_logic.re'),
        ('cyverse_encryption.re', '../../files/irods/etc/irods/cyverse_encryption.re'),
    ])
    test_rules.tearDownModule()


class _CyverseCoreTestCase(IrodsTestCase):
    """Base class for CyVerse core tests."""

    def __init__(self, method_name: str):
        super().__init__(method_name)
        self._test_file = None

    @property
    def artifact_file(self) -> str:
        """A file name to be used for testing"""
        if not self._test_file:
            self._test_file = iRODSPath(self.irods.zone, "home", self.irods.username, "tmp")
        return self._test_file

    def verify_msg_logged(self, msg_frag) -> bool:
        """Verify that a message fragment was logged"""
        for line in self.tail_rods_log():
            if msg_frag in line:
                return True
        return False


class CyverseCoreMkdataobjsessvarTest(_CyverseCoreTestCase):
    """Tests of _cyverse_core_mkDataObjSessVar"""

    def test(self):
        """Test it"""
        for p in IrodsTestCase.prep_path('/a/path'):
            with self.subTest(p=p):
                self.fn_test(
                    '_cyverse_core_mkDataObjSessVar', [p], IrodsVal.string('ipc-data-obj-/a/path'))


class _CyverseCoreDataobjcreated(ABC, _CyverseCoreTestCase):
    """The base class for _cyverse_core_dataObjCreated tests"""

    def setUp(self):
        super().setUp()
        test_rules.clear_rods_log()
        rule = f'''
            *dataObjInfo.logical_path = '/{self.irods.zone}/home/{self.irods.username}/obj';
            _cyverse_core_dataObjCreated(
                '{self.irods.username}', '{self.irods.zone}', *dataObjInfo, '{self.step()}' );
        '''
        self.exec_rule(self.mk_rule(rule), IrodsType.NONE)

    @abstractmethod
    def step(self) -> str:
        """The step being tested"""

    @property
    def coge_log_msg(self) -> str:
        """The message logged by the coge.re mock"""
        return f'coge_dataObjCreated({self.irods.username}, {self.irods.zone}, DataObjInfo)'

    @property
    def cyverselogic_log_msg(self) -> str:
        """The message logged by the cyverse_logic.re mock"""
        user = self.irods.username
        zone = self.irods.zone
        return f'cyverse_logic_dataObjCreated({user}, {zone}, DataObjInfo, {self.step()})'

    @property
    def cyverserepl_log_msg(self) -> str:
        """The message logged by cyverse_repl.re mock"""
        return f'cyverse_repl_dataObjCreated({self.irods.username}, {self.irods.zone}, DataObjInfo)'


class CyverseCoreDataobjcreatedFull(_CyverseCoreDataobjcreated):
    """Tests _cyverse_core_dataObjCreated where Step=FULL"""

    def test_coge(self):
        """verify coge called"""
        if not self.verify_msg_logged(self.coge_log_msg):
            self.fail('coge_dataObjCreated not called')

    def test_cyverselogic(self):
        """verify cyverse_logic called"""
        if not self.verify_msg_logged(self.cyverselogic_log_msg):
            self.fail('cyverse_logic_dataObjCreated not called')

    def test_cyverserepl(self):
        """verify cyverse_repl called"""
        if not self.verify_msg_logged(self.cyverserepl_log_msg):
            self.fail('cyverse_repl_dataObjCreated not called')

    def step(self):
        return "FULL"


class CyverseCoreDataobjcreatedStart(_CyverseCoreDataobjcreated):
    """Tests _cyverse_core_dataObjCreated where Step=START"""

    def test_coge(self):
        """verify coge called"""
        if not self.verify_msg_logged(self.coge_log_msg):
            self.fail('coge_dataObjCreated not called')

    def test_cyverselogic(self):
        """verify cyverse_logic called"""
        if not self.verify_msg_logged(self.cyverselogic_log_msg):
            self.fail('cyverse_logic_dataObjCreated not called')

    def test_cyverserepl(self):
        """verify cyverse_repl not called"""
        if self.verify_msg_logged(self.cyverserepl_log_msg):
            self.fail('cyverse_repl_dataObjCreated called')

    def step(self):
        return "START"


class CyverseCoreDataobjcreatedFinish(_CyverseCoreDataobjcreated):
    """Tests _cyverse_core_dataObjCreated where Step=FINISH"""

    def test_coge(self):
        """verify coge not called"""
        if self.verify_msg_logged(self.coge_log_msg):
            self.fail('coge_dataObjCreated called')

    def test_cyverselogic(self):
        """verify cyverse_logic called"""
        if not self.verify_msg_logged(self.cyverselogic_log_msg):
            self.fail('cyverse_logic_dataObjCreated not called')

    def test_cyverserepl(self):
        """verify cyverse_repl called"""
        if not self.verify_msg_logged(self.cyverserepl_log_msg):
            self.fail('cyverse_repl_dataObjCreated not called')

    def step(self):
        return "FINISH"


class CyverseCoreDataobjmetadatamodified(_CyverseCoreTestCase):
    """Tests of _cyverse_core_dataObjMetadataModified """

    def test_cyverse_logic(self):
        """Test _cyverse_logic version called """
        obj = self.irods.data_objects.create(self.artifact_file)
        try:
            cmd = f"""
                echo '{test_rules.IRODS_PASSWORD}' \
                    | isysmeta mod {self.artifact_file} datatype 'tar file'
            """
            subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=True,
                check=True,
                encoding='utf-8')
            msg = (
                "cyverse_logic_dataObjMetaMod("
                f"{self.irods.username}, {self.irods.zone}, {self.artifact_file})")
            if not self.verify_msg_logged(msg):
                self.fail("cyverse_logic_dataObjMetaMod not called")
        finally:
            obj.unlink(force=True)


class AccreateuserGroupTest(_CyverseCoreTestCase):
    """Tests of acCreateUser creating a group"""

    _GROUP = 'test_acCreateUser_group'

    def setUp(self):
        super().setUp()
        test_rules.clear_rods_log()
        self.irods.groups.create(self._GROUP)

    def tearDown(self):
        try:
            self.irods.groups.remove(self._GROUP)
        except GroupDoesNotExist:
            pass
        super().tearDown()

    def test_cyverse_logic_not_called(self):
        """Test that the cyverse_logic.re version of this PEP is called"""
        if self.verify_msg_logged("cyverse_logic_acCreateUser"):
            self.fail("cyverse_logic_acCreateUser called")

    def test_group_created(self):
        """Test that the group is created"""
        try:
            self.irods.groups.get(self._GROUP)
        except GroupDoesNotExist:
            self.fail("group wasn't created")

    @unittest.skip("not implemented")
    def test_group_not_in_public(self):
        """Test that the group is not in the public group"""


class AccreateuserAuthenticatedUserTest(_CyverseCoreTestCase):
    """Tests of acCreateUser creating an authenticated user"""

    _USERNAME = 'test_acCreateUser_user'

    def setUp(self):
        super().setUp()
        test_rules.clear_rods_log()
        self.irods.users.create(self._USERNAME, 'rodsuser')

    def tearDown(self):
        self.ensure_user_absent(self._USERNAME)
        super().tearDown()

    def test_cyverse_logic_called(self):
        """Test that the cyverse_logic.re version of this PEP is called"""
        msg = (
            "cyverse_logic_acCreateUser("
            f"{self.irods.username}, {self.irods.zone}, {self._USERNAME})"
        )
        if not self.verify_msg_logged(msg):
            self.fail("cyverse_logic_acCreateUser not called")

    @unittest.skip("not implemented")
    def test_user_created(self):
        """Test that a user is created"""

    @unittest.skip("not implemented")
    def test_user_in_public(self):
        """Test that the user is added to the public group"""


class AccreateuserUserTest(_CyverseCoreTestCase):
    """Tests of acCreateUser creating a normal user"""

    @unittest.skip("not implemented")
    def test_anonymous(self):
        """Test creation of anonymous user"""


class AccreateuserTest(_CyverseCoreTestCase):
    """Tests of acCreateUser"""

    @unittest.skip("not implemented")
    def test_create_groupadmin(self):
        """Test the createion of a group admin user"""

    @unittest.skip("not implemented")
    def test_create_rodsadmin(self):
        """Test the createion of a group admin user"""


class Acdatadeletepolicy(_CyverseCoreTestCase):
    """Tests of acDataDeletePolicy"""

    def test_cyverselogic_called(self):
        """Verify that the cyverse_logic.re is called"""
        obj_path = iRODSPath(self.irods.zone, 'home', self.irods.username, 'obj')
        obj = self.irods.data_objects.create(obj_path)
        obj.unlink(force=True)
        if not self.verify_msg_logged(f"cyverse_logic_acDataDeletePolicy({obj_path})"):
            self.fail("cyverse_logic_acDataDeletePolicy not called")


class Acdeletecollbyadminifpresent(_CyverseCoreTestCase):
    """Tests of acDeleteCollByAdminIfPresent"""

    _TEST_USER = 'test_acDeleteCollByAdminIfPresent'

    def setUp(self) -> None:
        super().setUp()
        self.ensure_user_exists(self._TEST_USER)
        self.ensure_user_absent(self._TEST_USER)

    def test_cyverse_logic(self):
        """Verify that the cyverse_logic version of this PEP is called"""
        if not self.verify_msg_logged("cyverse_logic_acDeleteCollByAdminIfPresent"):
            self.fail("cyverse_logic_acDeleteCollByAdminIfPresent not called")

    def test_home_deleted(self):
        """Verify that the home collection was deleted"""
        if self.irods.collections.exists(iRODSPath(self.irods.zone, 'home', self._TEST_USER)):
            self.fail("the home collection wasn't deleted")

    @unittest.skip("not implemented")
    def test_trash_deleted(self):
        """Verify that the trash collection was deleted"""


class Acpreconnect(_CyverseCoreTestCase):
    """Tests of acPreConnect"""

    def test_cyverse_logic(self):
        """Verify that the cyverse_logic version of this PEP is called"""
        _ = self.irods.data_objects.exists(self.artifact_file)
        if not self.verify_msg_logged("cyverse_logic_acPreConnect"):
            self.fail("cyverse_logic_acPreConnect wasn't called")


class Acsetrescschemeforcreate(_CyverseCoreTestCase):
    """Tests of acSetRescSchemeForCreate"""

    def test_cyverserepl_called(self):
        """Verify that the cyverse_repl.re version is called"""
        self.ensure_obj_absent(self.artifact_file)
        self.irods.data_objects.create(self.artifact_file)
        exp_msg = f'cyverse_repl_acSetRescSchemeForCreate({self.artifact_file})'
        if not self.verify_msg_logged(exp_msg):
            self.fail(f'cyverse_repl_acSetRescSchemeForCreate({self.artifact_file}) not called')
        self.ensure_obj_absent(self.artifact_file)


class Acsetrescschemeforrepl(_CyverseCoreTestCase):
    """Tests of acSetRescSchemeForRepl"""

    def test_cyverserepl_called(self):
        """Verify that the cyverse_repl.re version is called"""
        self.ensure_obj_absent(self.artifact_file)
        obj = self.irods.data_objects.create(self.artifact_file)
        obj.replicate()
        exp_msg = f'cyverse_repl_acSetRescSchemeForRepl({self.artifact_file})'
        if not self.verify_msg_logged(exp_msg):
            self.fail('cyverse_repl_acSetRescSchemeForRepl not called')
        self.ensure_obj_absent(self.artifact_file)


class PepApiCollCreatePostTest(_CyverseCoreTestCase):
    """Test pep_api_coll_create_post"""

    def __init__(self, method_name: str):
        super().__init__(method_name)
        self._test_coll = '/testing/home/rods/test_coll'

    def setUp(self):
        super().setUp()
        self._ensure_test_coll_absent()
        self.irods.collections.create(self._test_coll)

    def tearDown(self):
        self._ensure_test_coll_absent()
        super().tearDown()

    def _ensure_test_coll_absent(self):
        self.ensure_coll_absent(self._test_coll)

    def test_cyverseencryption_called(self):
        """Test that the cyverse_encryption PEP is called."""
        if not self.verify_msg_logged('cyverse_encryption_api_coll_create_post'):
            self.fail('cyverse_encryption_api_coll_create_post not called')

    def test_cyversetrash_called(self):
        """Test that the cyverse_trash PEP is called."""
        if not self.verify_msg_logged('cyverse_trash_api_coll_create_post'):
            self.fail('cyverse_trash_api_coll_create_post not called')


class PepApiDataObjCopyPostTest(_CyverseCoreTestCase):
    """Test pep_api_data_obj_copy_post"""

    def __init__(self, method_name: str):
        super().__init__(method_name)
        self._test_copy = '/testing/home/rods/test_copy'

    def setUp(self):
        super().setUp()
        self.ensure_obj_absent(self._test_copy)
        self.irods.data_objects.create(self.artifact_file)
        self.irods.data_objects.copy(self.artifact_file, self._test_copy)

    def tearDown(self):
        self.ensure_obj_absent(self._test_copy)
        self.ensure_obj_absent(self.artifact_file)
        super().tearDown()

    def test_cyverselogic_called(self):
        """Test that the cyverse_logic version of the rule is called"""
        if not self.verify_msg_logged('cyverse_logic_api_data_obj_copy_post'):
            self.fail('cyverse_logic_api_data_obj_copy_post not called')

    def test_cyverserepl_called(self):
        """Test that the cyverse_repl version of the rule is called"""
        if not self.verify_msg_logged('cyverse_repl_api_data_obj_copy_post'):
            self.fail('cyverse_repl_api_data_obj_copy_post not called')

    def test_cyversetrash_called(self):
        """Test that the cyverse_trash version of the rule is called"""
        if not self.verify_msg_logged('cyverse_trash_api_data_obj_copy_post'):
            self.fail('cyverse_trash_api_data_obj_copy_post not called')


class PepApiDataObjCopyPreTest(_CyverseCoreTestCase):
    """Test pep_api_data_obj_copy_pre"""

    def __init__(self, method_name: str):
        super().__init__(method_name)
        self._test_copy = '/testing/home/rods/test_copy'

    def setUp(self):
        super().setUp()
        self.ensure_obj_absent(self._test_copy)
        self.irods.data_objects.create(self.artifact_file)

    def tearDown(self):
        self.ensure_obj_absent(self._test_copy)
        self.ensure_obj_absent(self.artifact_file)
        super().tearDown()

    def test_cyverseencryption_called(self):
        """Test that the cyverse_encryption version of the rule is called"""
        self.irods.data_objects.copy(self.artifact_file, self._test_copy)
        if not self.verify_msg_logged('cyverse_encryption_api_data_obj_copy_pre'):
            self.fail('cyverse_encryption_api_data_obj_copy_pre not called')


class PepApiDataObjCreatePostTest(_CyverseCoreTestCase):
    """Test pep_api_data_obj_create_post"""

    def setUp(self):
        super().setUp()
        self.irods.data_objects.create(self.artifact_file)

    def tearDown(self):
        self.ensure_obj_absent(self.artifact_file)
        super().tearDown()

    def test_cyverselogic_called(self):
        """Test that the cyverse_logic version of the rule is called."""
        if not self.verify_msg_logged('cyverse_logic_api_data_obj_create_post'):
            self.fail('cyverse_logic_api_data_obj_create_post not called')

    def test_cyverserepl_called(self):
        """Test that the cyverse_repl version of the rule is called."""
        if not self.verify_msg_logged('cyverse_repl_api_data_obj_create_post'):
            self.fail('cyverse_repl_api_data_obj_create_post not called')

    def test_cyversetrash_called(self):
        """Test that the cyverse_trash version of the rule is called."""
        if not self.verify_msg_logged('cyverse_trash_api_data_obj_create_post'):
            self.fail('cyverse_trash_api_data_obj_create_post not called')


class PepApiDataObjCreatePreTest(_CyverseCoreTestCase):
    """Test pep_api_data_obj_create_pre"""

    def setUp(self):
        super().setUp()
        self.irods.data_objects.create(self.artifact_file)

    def tearDown(self):
        self.ensure_obj_absent(self.artifact_file)
        super().tearDown()

    def test_cyverseencryption_called(self):
        """Test that the rule is called."""
        if not self.verify_msg_logged('cyverse_encryption_api_data_obj_create_pre'):
            self.fail('cyverse_encryption_api_data_obj_create_pre not called')


class PepApiDataObjCreateAndStatPreTest(_CyverseCoreTestCase):
    """
    Test pep_api_data_obj_create_and_stat_pre.

    NOTE: As of iRODS 4.3.1, this PEP is not currently called by any iRODS client.
    """

    def test_cyverseencryption_called(self):
        """Test that cyverse_encryption's version of this rule"""
        self.exec_rule(
            self.mk_rule("pep_api_data_obj_create_and_stat_pre('', '', '', '')"), IrodsType.NONE)
        if not self.verify_msg_logged('pep_api_data_obj_create_and_stat_pre'):
            self.fail('pep_api_data_obj_create_and_stat_pre call not logged')


class PepApiDataObjOpenPreTest(_CyverseCoreTestCase):
    """Test pep_api_data_obj_open_pre"""

    def setUp(self):
        super().setUp()
        self.irods.data_objects.create(self.artifact_file)

    def tearDown(self):
        self.ensure_obj_absent(self.artifact_file)
        super().tearDown()

    def test_cyverseencryption_called(self):
        """Test that the rule is called."""
        with self.irods.data_objects.open(self.artifact_file, mode='r', create=False):
            if not self.verify_msg_logged('cyverse_encryption_api_data_obj_create_pre'):
                self.fail('ipcEncryption_api_data_obj_open_pre not called')


class PepApiDataObjOpenAndStatPreTest(_CyverseCoreTestCase):
    """
    Test pep_api_data_obj_open_and_stat_pre"

    NOTE: As of iRODS 4.3.1, this PEP is not currently called by any iRODS client.
    """

    def test_cyverseencryption_called(self):
        """Test that cyverse_encryption's version of this rule"""
        self.exec_rule(
            self.mk_rule("pep_api_data_obj_open_and_stat_pre('', '', '', '')"), IrodsType.NONE)
        if not self.verify_msg_logged('pep_api_data_obj_open_and_stat_pre'):
            self.fail('pep_api_data_obj_open_and_stat_pre call not logged')


class PepApiDataObjPutTest(_CyverseCoreTestCase):
    """Tests pep_api_data_obj_put_*"""

    def setUp(self):
        super().setUp()
        if not self.put_empty(self.artifact_file):
            raise RuntimeError(f"Failed to upload {self.artifact_file}")

    def tearDown(self):
        self.ensure_obj_absent(self.artifact_file)
        super().tearDown()

    @unittest.skipIf(
        test_rules.irods_release_before((4, 3, 4)),
        "pep_api_data_obj_put_pre has memory leak. Fixed in 4.3.4")
    def test_cyverseencryption_called(self):
        """Test that the rule is called."""
        if not self.verify_msg_logged('cyverse_encryption_api_data_obj_put_pre'):
            self.fail('cyverse_encryption_api_data_obj_put_pre not called')

    def test_cyverselogic_called(self):
        """Test that cyverse_logic's version of this rule is called."""
        if not self.verify_msg_logged('cyverse_logic_api_data_obj_put_post'):
            self.fail('cyverse_logic_api_data_obj_put_post not called')

    def test_cyverserepl_called(self):
        """Test that cyverse_repl's version of this rule is called."""
        if not self.verify_msg_logged('cyverse_repl_api_data_obj_put_post'):
            self.fail('cyverse_repl_api_data_obj_put_post not called')

    def test_cyversetransfertracking_called(self):
        """
        Test that cyverse_transfer_tracking's version of this rule is called.
        """
        if not self.verify_msg_logged('cyverse_transfer_tracking_api_data_obj_put_post'):
            self.fail('cyverse_transfer_tracking_api_data_obj_put_post not called')

    def test_cyversetrash_called(self):
        """Test that cyverse_trash's version of this rule is called."""
        if not self.verify_msg_logged('cyverse_trash_api_data_obj_put_post'):
            self.fail('cyverse_trash_api_data_obj_put_post not called')


class PepApiDataObjRenameTest(_CyverseCoreTestCase):
    """Test pep_api_data_obj_rename_pre"""

    def __init__(self, method_name: str):
        super().__init__(method_name)
        self._test_rename = '/testing/home/rods/test_rename'

    def setUp(self):
        super().setUp()
        self.irods.data_objects.create(self.artifact_file)
        self.irods.data_objects.move(self.artifact_file, self._test_rename)

    def tearDown(self):
        self.ensure_obj_absent(self._test_rename)
        super().tearDown()

    def test_cyverseencryption_post_called(self):
        """Test that the cyverse_encryption logic attached to this post PEP is called"""
        if not self.verify_msg_logged("cyverse_encryption_api_data_obj_rename_post"):
            self.fail('cyverse_encryption_api_data_obj_rename_post not called')

    def test_cyverseencryption_pre_called(self):
        """Test that the cyverse_encryption logic attached to this pre PEP is called"""
        if not self.verify_msg_logged("cyverse_encryption_api_data_obj_rename_pre"):
            self.fail('cyverse_encryption_api_data_obj_rename_pre not called')

    def test_cyversetrash_post_called(self):
        """Test that the cyverse_trash logic attached to the post PEP is called"""
        if not self.verify_msg_logged("cyverse_trash_api_data_obj_rename_post"):
            self.fail('cyverse_trash_api_data_obj_rename_post not called')

    def test_cyversetrash_pre_called(self):
        """Test that the cyverse_trash logic attached to the pre PEP is called"""
        if not self.verify_msg_logged("cyverse_trash_api_data_obj_rename_pre"):
            self.fail('cyverse_trash_api_data_obj_rename_pre not called')


class PepApiDataObjUnlinkTest(_CyverseCoreTestCase):
    """Tests of pep_api_data_obj_unlink PEPs"""

    def setUp(self):
        super().setUp()
        self._data = "/testing/home/rods/file"
        self.irods.data_objects.create(self._data)

    def tearDown(self):
        self.ensure_obj_absent("/testing/trash/home/rods/file")
        self.ensure_obj_absent(self._data)

    def test_cyversetrash_except_called(self):
        """Test that the cyverse_trash logic attached to the except version of this PEP is called"""
        no_unlink = "/testing/home/rods/no-unlink"
        try:
            self.irods.data_objects.create(no_unlink)
            self.irods.data_objects.unlink(no_unlink)
        except FAIL_ACTION_ENCOUNTERED_ERR:
            pass
        if not self.verify_msg_logged("cyverse_trash_api_data_obj_unlink_except"):
            self.fail('cyverse_trash_api_data_obj_unlink_except not called')
        self.ensure_obj_absent(no_unlink)

    def test_cyversetrash_post_called(self):
        """Test that the cyverse_trash logic attached to the post version of this  PEP is called"""
        self.irods.data_objects.unlink(self._data)
        if not self.verify_msg_logged("cyverse_trash_api_data_obj_unlink_post"):
            self.fail('cyverse_trash_api_data_obj_unlink_post not called')

    def test_cyversetrash_pre_called(self):
        """Test that the cyverse_trash logic attached to the pre version of this  PEP is called"""
        self.irods.data_objects.unlink(self._data)
        if not self.verify_msg_logged("cyverse_trash_api_data_obj_unlink_pre"):
            self.fail('cyverse_trash_api_data_obj_unlink_pre not called')


class PepApiRmCollTest(_CyverseCoreTestCase):
    """Tests of pep_api_rm_coll PEPs"""

    def setUp(self):
        super().setUp()
        try:
            self.irods.collections.remove(f'/{self.irods.zone}/missing')
        except CAT_NO_ROWS_FOUND:
            pass

    def test_cyversetrash_except_called(self):
        """Test that the cyverse_trash logic attached to the except version of this PEP is called"""
        if not self.verify_msg_logged("cyverse_trash_api_rm_coll_except"):
            self.fail('cyverse_trash_api_rm_coll_except not called')

    def test_cyversetrash_pre_called(self):
        """Test that the cyverse_trash logic attached to the pre version of this PEP is called"""
        if not self.verify_msg_logged("cyverse_trash_api_rm_coll_pre"):
            self.fail('cyverse_trash_api_rm_coll_pre not called')


@test_rules.unimplemented
class PepApiStructFileExtAndRegPre(_CyverseCoreTestCase):
    """Test pep_api_struct_file_ext_and_reg_pre

    XXX: This PEP is broken because of bug
    https://github.com/irods/irods/issues/7413. It is fixed in iRODS 4.3.2.
    """


class CyverseCorePublicTest(_CyverseCoreTestCase):
    """Test the public entities cyverse_core.re rule-base"""

    @unittest.skip("not implemented")
    def test_acsetnumthreads(self):
        """Test acSetNumThreads"""

    @unittest.skip("not implemented")
    def test_acpreprocformodifyaccesscontrol(self):
        """Test acPreProcForModifyAccessControl"""

    @unittest.skip("not implemented")
    def test_acpreprocformodifyavumetadata(self):
        """Test acPreProcForModifyAVUMetadata"""

    @unittest.skip("not implemented")
    def test_acppreprocforrmcoll(self):
        """Test acPreProcForRmColl"""

    @unittest.skip("not implemented")
    def test_acpostprocforcollcreate(self):
        """Test acPostProcForCollCreate"""

    @unittest.skip("not implemented")
    def test_acpostprocfordatacopyreceived(self):
        """Test acPostProcForDataCopyReceived"""

    @unittest.skip("not implemented")
    def test_acpostprocfordelete(self):
        """Test acPostProcForDelete"""

    @unittest.skip("not implemented")
    def test_acpostprocformodifyaccesscontrol(self):
        """Test acPostProcForModifyAccessControl"""

    @unittest.skip("not implemented")
    def test_acpostprocformodifyavumetadata(self):
        """Test acPostProcForModifyAVUMetadata"""

    @unittest.skip("not implemented")
    def test_acpostprocforobjrename(self):
        """Test acPostProcForObjRename"""

    @unittest.skip("not implemented")
    def test_acpostprocforopen(self):
        """Test acPostProcForOpen"""

    @unittest.skip("not implemented")
    def test_acpostprocforparalleltransferreceived(self):
        """Test acPostProcForParallelTransferReceived"""

    @unittest.skip("not implemented")
    def test_pepapibulkdataobjputpost(self):
        """Test pep_api_bulk_data_obj_put_post """

    @unittest.skip("not implemented")
    def test_pepapibulkdataobjregpost(self):
        """Test pep_api_bulk_data_obj_reg_post """

    @unittest.skip("not implemented")
    def test_pepapidataobjclosepost(self):
        """Test pep_api_data_close_post """

    @unittest.skip("not implemented")
    def test_pepapidataobjcopypost(self):
        """Test pep_api_data_obj_copy_post"""

    @unittest.skip("not implemented")
    def test_pepapidataobjcreatepost(self):
        """Test pep_api_data_obj_create_post"""

    @unittest.skip("not implemented")
    def test_pepapidataobjcreateandstatpost(self):
        """Test pep_api_data_obj_create_and_stat_post"""

    @unittest.skip("not implemented")
    def test_pepapidataobjgetpost(self):
        """Test pep_api_data_obj_get_post"""

    @unittest.skip("not implemented")
    def test_pepapidataobjopenandstatpost(self):
        """Test pep_api_data_obj_open_and_stat_post"""

    @unittest.skip("not implemented")
    def test_pepapidataobjopenpost(self):
        """Test pep_api_data_obj_open_post"""

    @unittest.skip("not implemented")
    def test_pepapidataobjopenandstatpre(self):
        """Test pep_api_data_obj_open_and_stat_pre"""

    @unittest.skip("not implemented")
    def test_pepapidataobjreadpost(self):
        """Test pep_api_data_obj_read_post"""

    @unittest.skip("not implemented")
    def test_pepapidataobjwritepost(self):
        """Test pep_api_data_obj_write_post"""

    @unittest.skip("not implemented")
    def test_pepapiphypathregpost(self):
        """Test pep_api_phy_path_reg_post"""

    @unittest.skip("not implemented")
    def test_pepapireplicaclosepost(self):
        """Test pep_api_replica_close_post"""

    @unittest.skip("not implemented")
    def test_pepapireplicaopenpost(self):
        """Test pep_api_replica_open_post"""

    @unittest.skip("not implemented")
    def test_pepapirmcollpre(self):
        """Test pep_api_rm_coll_pre"""

    @unittest.skip("not implemented")
    def test_pepapitouchpost(self):
        """Test pep_api_touch_post"""

    @unittest.skip("not implemented")
    def test_pepdatabaseclosepost(self):
        """Test pep_database_close_post """

    @unittest.skip("not implemented")
    def test_pepdatabaseclosefinally(self):
        """Test pep_database_close_finally """

    @unittest.skip("not implemented")
    def test_pepdatabasemoddataobjmetapost(self):
        """Test pep_database_mod_data_obj_meta_post """

    @unittest.skip("not implemented")
    def test_pepdatabaseregdataobjpost(self):
        """Test pep_database_reg_data_obj_post """

    @unittest.skip("not implemented")
    def test_pepresourceresolvehierarchypre(self):
        """Test pep_resource_resolve_hierarchy_pre """


if __name__ == "__main__":
    unittest.main()
