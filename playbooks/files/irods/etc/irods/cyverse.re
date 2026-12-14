# This is a library of rules to support service specific policies.
#
# © 2023 The Arizona Board of Regents on behalf of The University of Arizona.
# For license information, see https://cyverse.org/license.

@include 'cyverse-env'

_cyverse_HOME = '/' ++ cyverse_ZONE ++ '/home'


#
# These are list manipulation functions
#

# Determine whether a list contains a certain item
#
# Parameters:
#  Item  the test item
#  List  the list being inspected
#
cyverse_contains : ? * list ? -> boolean
cyverse_contains(*Item, *List) =
	if size(*List) == 0 then false
	else if *Item == hd(*List) then true
	else cyverse_contains(*Item, tl(*List))


#
# These are string manipulation functions
#

# Determines whether or not the string in the first argument ends with the
# string in the second argument.
#
# Parameters:
#  Str     the string being tested
#  Suffix  the suffix being matched
#
cyverse_endsWith : string * string -> boolean
cyverse_endsWith(*Str, *Suffix) =
	if strlen(*Str) < strlen(*Suffix) then false
	else if substr(*Str, strlen(*Str) - strlen(*Suffix), strlen(*Str)) != *Suffix then false
	else true

# Determines whether or not the string in the first argument starts with the
# string in the second argument.
#
# Parameters:
#  Str     the string being tested
#  Prefix  the prefix to be matched
#
cyverse_startsWith : string * string -> boolean
cyverse_startsWith(*Str, *Prefix) =
	if strlen(*Str) < strlen(*Prefix) then false
	else if substr(*Str, 0, strlen(*Prefix)) != *Prefix then false
	else true

# Removes a prefix from a string.
#
# Parameters:
#  Orig      the string with the unwanted prefix
#  Prefixes  the set of prefixes to potentially remove
#
cyverse_rmPrefix : string * list string -> string
cyverse_rmPrefix(*Orig, *Prefixes) =
	if size(*Prefixes) == 0 then *Orig
	else
		if cyverse_startsWith(*Orig, hd(*Prefixes))
		then substr(*Orig, strlen(hd(*Prefixes)), strlen(*Orig))
		else cyverse_rmPrefix(*Orig, tl(*Prefixes))


#
# These are functions for inspecting `KeyValPair_PI` objects
#


# Tests to see if the given map contains the given key.
#
# Parameters:
#  KVMap  the map being inspected
#  Key    the key to check for
#
cyverse_hasKey : `KeyValPair_PI` * string -> boolean
cyverse_hasKey(*KVMap, *Key) = errorcode(*KVMap."*Key") == 0

# Tests to see if the given map contains the given key with a nonempty value.
#
# Parameters:
#  KVMap  the map being inspected
#  Key    the key to check for
#
cyverse_hasKV : `KeyValPair_PI` * string -> boolean
cyverse_hasKV(*KVMap, *Key) = if cyverse_hasKey(*KVMap, *Key) then *KVMap."*Key" != '' else false

# Retrieves the value of the given key from the given map. If the key isn't
# found, it returns the empty string.
#
# Parameters:
#  KVMap  the map being inspected
#  Key    the key used to lookup the value
#
cyverse_getValue : `KeyValPair_PI` * string -> string
cyverse_getValue(*KVMap, *Key) = if cyverse_hasKey(*KVMap, *Key) then *KVMap.'*Key' else ''


#
# File Modes
#

# Indicates that a file was created
cyverse_FILE_CREATE : string
cyverse_FILE_CREATE = '1'

# Indicates that a file was opened for writing
cyverse_FILE_OPEN_WRITE : string
cyverse_FILE_OPEN_WRITE = '3'


#
# File Open Flags
#

# Indicates that a replica's open mode is 'r', i.e., read-only
cyverse_OPEN_FLAG_R : string
cyverse_OPEN_FLAG_R = '0'

# Indicates that a replica's open mode is 'r+' or 'a+' no create, i.e.,
# read-write, where writes append.
cyverse_OPEN_FLAG_RP : string
cyverse_OPEN_FLAG_RP = '2'

# Indicates that a replicas's open mode is 'w' no create, i.e., write-only,
# where the replica is truncated.
cyverse_OPEN_FLAG_W : string
cyverse_OPEN_FLAG_W = '513'

# Indicates that a replica's open mode is 'w' create, i.e., write-only, where
# the replica need not exist, but if it does, it will be truncated.
cyverse_OPEN_FLAG_W_CREATE : string
cyverse_OPEN_FLAG_W_CREATE = '577'

# Indicates that a replica's open mode is 'w+' no create, i.e., read-write,
# where the replica is truncated.
cyverse_OPEN_FLAG_WP : string
cyverse_OPEN_FLAG_WP = '514'

# Indicates that a replica's open mode is 'w+' create, i.e., read-write, where
# the replica need not exist, but if it does, it will be truncated.
cyverse_OPEN_FLAG_WP_CREATE : string
cyverse_OPEN_FLAG_WP_CREATE = '578'

# Indicates that a replica's open mode is 'a' no create, i.e., write-only, where
# writes append.
cyverse_OPEN_FLAG_A : string
cyverse_OPEN_FLAG_A = '1'

# Indicates that a replica's open mode is 'a' create, i.e., write-only, where
# the replica need not exist and writes append.
cyverse_OPEN_FLAG_A_CREATE : string
cyverse_OPEN_FLAG_A_CREATE = '65'

# Indicates that a replica's open mode is 'a+' create, i.e., read-write, where
# the replica need not exist and writes append.
cyverse_OPEN_FLAG_AP_CREATE : string
cyverse_OPEN_FLAG_AP_CREATE = '66'

# Determines if a data object was truncated on open.
#
# Parameters:
#  OpenFlags  the open flag set
#
cyverse_replTruncated : string -> boolean
cyverse_replTruncated(*OpenFlags) =
	*OpenFlags == cyverse_OPEN_FLAG_W || *OpenFlags == cyverse_OPEN_FLAG_W_CREATE ||
	*OpenFlags == cyverse_OPEN_FLAG_WP || *OpenFlags == cyverse_OPEN_FLAG_WP_CREATE


#
# These are the constants used by iRODS to identity the type of an entity.
#

# Identifies a collection
cyverse_COLL : string
cyverse_COLL = '-C'

# Identifies a data object
cyverse_DATA_OBJ : string
cyverse_DATA_OBJ = '-d'

# Identifies a resource
cyverse_RESC : string
cyverse_RESC = '-R'

# Identifies a user
cyverse_USER : string
cyverse_USER = '-u'

# tests whether a given entity type identifier indicates a collection
#
# Parameters:
#  Type  the entity type identifier
#
# NB: Sometimes iRODS passes `-c` to indicate a collection
#
cyverse_isColl : string -> boolean
cyverse_isColl(*Type) = *Type == cyverse_COLL || *Type == '-c'

# tests whether a given entity type identifier indicates a data object
#
# Parameters:
#  Type  the entity type identifier
#
cyverse_isDataObj : string -> boolean
cyverse_isDataObj(*Type) = *Type == cyverse_DATA_OBJ

# tests whether a given entity type identifier indicates a collection or a data
# object
#
# Parameters:
#  Type  the entity type identifier
#
cyverse_isFSType : string -> boolean
cyverse_isFSType(*Type) = cyverse_isColl(*Type) || cyverse_isDataObj(*Type)

# tests whether a given entity type identifier indicates a resource
#
# Parameters:
#  Type  the entity type identifier
#
# NB: Sometimes iRODS passes `-r` to indicated a resource
#
cyverse_isResc : string -> boolean
cyverse_isResc(*Type) = *Type == cyverse_RESC || *Type == '-r'

# tests whether a given entity type identifier indicates a user
#
# Parameters:
#  Type  the entity type identifier
#
cyverse_isUser : string -> boolean
cyverse_isUser(*Type) = *Type == cyverse_USER

# Looks up the type of an entity
#
# PARAMETERS:
#  Entity  the name of a resource or user or the path of a collection or data
#          object
#
# RETURNS:
#  It returns the type or '' if the type of Entity can't be determined
#
cyverse_getEntityType : forall X in {path string}, X -> string
cyverse_getEntityType(*Entity) =
	let *entity = str(*Entity) in
	let *type = '' in
	let *ec = errormsg(msiGetObjType(*entity, *type), *err) in
	if *ec < 0 then let *_ = writeLine('serverLog', 'msiGetObjType(*entity) -> *ec: "*err"') in ''
	else
		if cyverse_isColl(*type) then cyverse_COLL
		else if cyverse_isDataObj(*type) then cyverse_DATA_OBJ
		else if cyverse_isResc(*type) then cyverse_RESC
		else if cyverse_isUser(*type) then cyverse_USER
		else *type


#
# Logic for working with data objects
#

# Looks up data object's DB Id
#
# PARAMETERS:
#  Path  the absolute path to the data object
#
# RETURNS:
#  It returns the DB Id if the object exists, otherwise it return -1.
#
cyverse_getDataId : forall X in {path string}, X -> int
cyverse_getDataId(*Path) =
	let *collPath = '' in
	let *dataObjName = '' in
	let *_ = msiSplitPath(str(*Path), *collPath, *dataObjName) in
	let *id = -1 in
	let *_ = foreach ( *rec in
			SELECT DATA_ID WHERE COLL_NAME = *collPath AND DATA_NAME = *dataObjName
		) { *id = int(*rec.DATA_ID) } in
	*id

# Looks up a data object's path given its DB Id
#
# PARAMETERS:
#  Id  the object's ICAT DB Id
#
# RETURNS:
#  It return the absolute path to the object if it exists, otherwise it returns /
#
cyverse_getDataPath : int -> path
cyverse_getDataPath(*Id) =
# XXX - As of iRODS 4.3.1, deferred rules don't propagate ticket information
# 	let *path = / in
# 	let *_ = foreach (*rec in SELECT COLL_NAME, DATA_NAME WHERE DATA_ID = '*Id') {
# 			*path = /(*rec.COLL_NAME ++ '/' ++ *rec.DATA_NAME);
# 		} in
# 	*path
	let *fmtArg = execCmdArg('%s/%s') in
	let *queryArg = execCmdArg("select COLL_NAME, DATA_NAME where DATA_ID = '*Id'") in
	let *argStr = '*fmtArg *queryArg' in
	let *status = errormsg(msiExecCmd('iquest-exec', *argStr, '', '', '', *resp), *err) in
	if *status < 0
		then
			let *_ = msiGetStderrInExecCmdOut(*resp, *msg) in
			let *_ = writeLine('serverLog', 'failed to resolve data object *Id: *err (*msg)') in
			/
		else
			let *_ = msiGetStdoutInExecCmdOut(*resp, *path) in
			let *path = trimr(*path, '\n') in
			/*path
# XXX - ^^^


# Determine the size, type, and owner of a data object
#
# PARAMETERS:
#  Path  the logical path to the data object
#
# RETURNS:
#  It returns a dictionary with four fields. 'size' holds the size in bytes.
#  'type' holds the file type. 'ownerName' holds the username of the owner, and
#  'ownerZone' holds the authentication zone for the owner. If the data object
#  doesn't exist, all values are left empty.
#
# XXX: As of iRODS 4.3.1, having `KeyValPair_PI` as a return type causes issues
#      for dynamic typing
# cyverse_getDataInfo : forall X in {path string}, X -> `KeyValPair_PI`
# XXX: ^^^
cyverse_getDataInfo(*Path) =
	let *info.'size' = '' in
	let *info.'type' = '' in
	let *info.ownerName = '' in
	let *info.ownerZone = '' in
	let *collPath = '' in
	let *dataName = '' in
	let *_ = msiSplitPath(str(*Path), *collPath, *dataName) in
	let *_ = foreach( *rec in
			SELECT DATA_SIZE, DATA_TYPE_NAME, DATA_OWNER_NAME, DATA_OWNER_ZONE
			WHERE COLL_NAME == *collPath AND DATA_NAME == *dataName AND DATA_REPL_STATUS == '1'
		) {
			*info.'size' = *rec.DATA_SIZE;
			*info.'type' = *rec.DATA_TYPE_NAME;
			*info.ownerName = *rec.DATA_OWNER_NAME;
			*info.ownerZone = *rec.DATA_OWNER_ZONE;
			break;
		} in
	*info


#
# Action tracking
#

_cyverse_mkActionKey(*RuleBase, *EntityId) = *RuleBase ++ '-' ++ str(*EntityId) ++ '-ROOT_ACTION'

# Determine if this is the current action on the given entity within the given
# rule base.
#
# PARAMETERS:
#  RuleBase  the rule base that would trigger the action
#  Action    the action in question
#  SubjId    the entity's DB Id that is subject to the action
#
# RETURNS:
#  whether or not this is the current action action on the given entity
#
cyverse_isCurrentAction : string * string * int -> boolean
cyverse_isCurrentAction(*RuleBase, *Action, *SubjId) =
	cyverse_getValue(temporaryStorage, _cyverse_mkActionKey(*RuleBase, *SubjId)) == *Action

# Register the current action for the given entity.
#
# PARAMETERS:
#  RuleBase  (string) the rule base triggering the action
#  Action    (string) the action being performed
#  SubjId    (int) the entity's DB Id that is subject to the action
#
cyverse_registerAction(*RuleBase, *Action, *SubjId) {
	*key = _cyverse_mkActionKey(*RuleBase, *SubjId);

	if (!cyverse_hasKV(temporaryStorage, *key)) {
		temporaryStorage."*key" = *Action;
	}
}

# Unregister the current action for the given entity.
#
# PARAMETERS:
#  RuleBase  (string) the rule base triggering the action
#  Action    (string) the action being performed
#  SubjId    (int) the entity's DB Id that is subject to the action
#
cyverse_unregisterAction(*RuleBase, *Action, *SubjId) {
	*key = _cyverse_mkActionKey(*RuleBase, *SubjId);
	temporaryStorage."*key" = '';
}


#
# This is the resource restriction logic for project-specific resources.
#

# This function determines whether or not a request to put a data object replica
# on a project-specific resource should be blocked.
#
# PARAMETERS:
#  Op           the operation triggering the resource selection logic
#  ProjResc     the root resource dedicated to a project
#  ReqRescHier  the requested resource hierarchy
#  DataPath     the path to the data object in question
#
# RETURNS:
#  It returns true if operation is attempting to create a replica on a project
#  resource and the resource isn't the default resource, but is the requested
#  resource, and the data path isn't under one of a project's collections.
#  Otherwise, it returns true.
#
cyverse_blockRescReq : forall X in {path string}, string * string * string * X -> boolean
cyverse_blockRescReq(*Op, *ProjResc, *ReqRescHier, *DataPath) =
	let *reqResc = hd(split(*ReqRescHier, ';')) in
	if *Op == 'OPEN' || *Op == 'UNLINK' then false
	else if *ProjResc == cyverse_DEFAULT_RESC || *reqResc != *ProjResc then false
	else
		let *block = true in
		let *_ = foreach( *rec in
				SELECT META_RESC_ATTR_VALUE
				WHERE RESC_NAME = *ProjResc AND META_RESC_ATTR_NAME = 'ipc::hosted-collection'
			) { *block = *block && !(str(*DataPath) like *rec.META_RESC_ATTR_VALUE ++ '/*'); } in
		*block


#
# This is the service support logic
#

# This function checks to see if a collection or data object is inside a user
# collection managed by a service.
#
# PARAMETERS:
#  SvcUser  the iRODS user name used by the service
#  SvcColl  the name of the user collection managed by the service
#  Path     the path to the collection or data object of interest
#
# RETURNS:
#  It returns true if the collection or data object is inside the user
#  collection, otherwise it returns false.
#
_cyverse_isForSvc(*SvcUser, *SvcColl, *Path) =
	let *path = str(*Path) in
	*path like regex _cyverse_HOME ++ '/[^/]+/*SvcColl($|/.*)'
	&& !(*path like _cyverse_HOME ++ '/*SvcUser/*')
	&& !(*path like _cyverse_HOME ++ '/shared/*')

# This rule gives access to a service for a collection and everything in it.
#
# PARAMETERS:
#  SvcUser   the iRODS user name used by the service
#  Perm      the permission to grant. It should be 'null', 'read', 'write', or
#            'own'.
#  CollPath  the path to the collection of begin given access to
#
_cyverse_giveAccessColl(*SvcUser, *Perm, *CollPath) {
	*path = str(*CollPath);
	writeLine('serverLog', 'permitting *SvcUser *Perm access to *path and everything in it');
	msiSetACL('recursive', *Perm, *SvcUser, *path);
}

# This rule gives access to a service for a data object.
#
# PARAMETERS:
#  SvcUser  the iRODS user name used by the service
#  Perm     the permission to grant. It should be 'null', 'read', 'write', or
#           'own'.
#  ObjPath  the path to the data object of begin given access to
#
_cyverse_giveAccessDataObj(*SvcUser, *Perm, *ObjPath) {
	*path = str(*ObjPath);
	writeLine('serverLog', 'permitting *SvcUser *Perm access to *path');
	msiSetACL('default', *Perm, *SvcUser, *path);
}

# This rule ensures that a service user gets access to a presumably newly
# created collection if it were created inside a user collection managed by the
# service.
#
# PARAMETERS:
#  SvcUser   the iRODS user name used by the service
#  SvcColl   the name of the user collection managed by the service
#  Perm      the permission to grant. It should be 'null', 'read', 'write', or
#            'own'.
#  CollPath  the path to the collection of interest
#
cyverse_ensureAccessOnCreateColl(*SvcUser, *SvcColl, *Perm, *CollPath) {
	if (_cyverse_isForSvc(*SvcUser, *SvcColl, *CollPath)) {
		_cyverse_giveAccessColl(*SvcUser, *Perm, *CollPath);
	}
}

# This rule ensures that a service user gets access to a presumably newly
# created data object if it were created inside a user collection managed by the
# service.
#
# PARAMETERS:
#  SvcUser  the iRODS user name used by the service
#  SvcColl  the name of the user collection managed by the service
#  Perm     the permission to grant. It should be 'null', 'read', 'write', or
#           'own'.
#  ObjPath  the path to the data object of interest
#
cyverse_ensureAccessOnCreateDataObj(*SvcUser, *SvcColl, *Perm, *ObjPath) {
	if (_cyverse_isForSvc(*SvcUser, *SvcColl, *ObjPath)) {
		_cyverse_giveAccessDataObj(*SvcUser, *Perm, *ObjPath);
	}
}

# This rule ensures that a service user gets access to a collection or data
# object if it has been moved into a user collection managed by the service.
#
# PARAMETERS:
#  SvcUser  the iRODS user name used by the service
#  SvcColl  the name of the user collection managed by the service
#  Perm     the permission to grant. It should be 'null', 'read', 'write', or
#           'own'.
#  OldPath  the original iRODS path to the entity
#  NewPath  the new iRODS path to the entity
#
cyverse_ensureAccessOnMv(*SvcUser, *SvcColl, *Perm, *OldPath, *NewPath) {
	if (
		!_cyverse_isForSvc(*SvcUser, *SvcColl, *OldPath)
		&& _cyverse_isForSvc(*SvcUser, *SvcColl, *NewPath)
	) {
		*type = cyverse_getEntityType(*NewPath);

		if (cyverse_isColl(*type)) {
			_cyverse_giveAccessColl(*SvcUser, *Perm, *NewPath);
		} else if (cyverse_isDataObj(*type)) {
			_cyverse_giveAccessDataObj(*SvcUser, *Perm, *NewPath);
		}
	}
}


#
# Protected AVU override
#

# This rule sets a protected AVU on an entity as a rodsadmin user. The user that
# caused the setting of the AVU needs at least read permission on the Entity.
#
# PARAMETERS:
#  Entity  the name of a resource or user or the path of a collection or data
#          object
#  Attr    the protected attribute being set
#  Val     the value to set
#  Unit    the unit of the value
#
cyverse_setProtectedAVU(*Entity, *Attr, *Val, *Unit) {
	*cmdArg = execCmdArg('set');
	*typeArg = execCmdArg(cyverse_getEntityType(*Entity));
	*entityArg = execCmdArg(str(*Entity));
	*attrArg = execCmdArg(*Attr);
	*valArg = execCmdArg(*Val);
	*unitArg = execCmdArg(*Unit);
	*argStr = "*cmdArg *typeArg *entityArg *attrArg *valArg *unitArg";
	*status = errormsg(msiExecCmd('imeta-exec', *argStr, "null", "null", "null", *out), *msg);

	if (*status != 0) {
		msiGetStderrInExecCmdOut(*out, *err);
		writeLine('serverLog', "DS: Failed to set AVU *Attr on *Entity");
		writeLine('serverLog', "DS: *msg");
		writeLine('serverLog', "DS: *err");
	}

	*status;
}
