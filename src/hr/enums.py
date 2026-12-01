from enum import StrEnum


class EmployeeKind(StrEnum):
    """Штатный сотрудник или специалист по гражданско-правовому договору (FHSH / ГПД)."""

    STAFF = "STAFF"
    FHSH = "FHSH"


class EmployeeStatus(StrEnum):
    ACTIVE = "ACTIVE"
    ON_LEAVE = "ON_LEAVE"
    DISMISSED = "DISMISSED"


class EmployeeFileCategory(StrEnum):
    DIPLOMA = "DIPLOMA"
    CERTIFICATE = "CERTIFICATE"
    PASSPORT_SCAN = "PASSPORT_SCAN"
    OBJECTIVE = "OBJECTIVE"
    CONTRACT = "CONTRACT"
    ORDER = "ORDER"
    PHOTO = "PHOTO"
    OTHER = "OTHER"


class HrAuditAction(StrEnum):
    PII_VIEW = "PII_VIEW"
    PII_UPDATE = "PII_UPDATE"
    FILE_UPLOAD = "FILE_UPLOAD"
    FILE_DOWNLOAD = "FILE_DOWNLOAD"
    FILE_DELETE = "FILE_DELETE"
    EMPLOYEE_CREATE = "EMPLOYEE_CREATE"
    EMPLOYEE_UPDATE = "EMPLOYEE_UPDATE"
    EMPLOYEE_DELETE = "EMPLOYEE_DELETE"
