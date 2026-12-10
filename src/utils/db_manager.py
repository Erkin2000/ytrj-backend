from src.account.repositories.user_rep import UserRepository
from src.act.repositories.act_rep import ActRepository, ContractRepository
from src.application.repositories.application_rep import ApplicationRepository
from src.application.repositories.bank_rep import BankRepository
from src.application.repositories.council_assignment_rep import CouncilAssignmentRepository
from src.application.repositories.demand_document_rep import DemandDocumentRepository
from src.application.repositories.resource_allocation_rep import ResourceAllocationRepository
from src.application.repositories.scoring_rep import ScoringAttemptRepository
from src.application.repositories.status_history_rep import StatusHistoryRepository
from src.auth.repositories.refresh_token_rep import RefreshTokenRepository
from src.bulletin.repositories.bulletin_rep import BulletinRepository
from src.faq.repositories.faq_rep import FaqRepository
from src.hr.repositories.hr_rep import (
    HrAuditLogRepository,
    HrDepartmentRepository,
    HrEmployeeFileRepository,
    HrEmployeeRepository,
    HrPositionRepository,
)
from src.news.repositories.news_rep import NewsRepository
from src.product.repositories.product_rep import ProductRepository
from src.rbac.repositories.permission_rep import PermissionRepository
from src.rbac.repositories.role_rep import RoleRepository
from src.registry.repositories.registry_rep import RegistryRepository
from src.website.repositories.website_rep import WebsiteRepository
from src.vacancy.repositories.vacancy_rep import VacancyRepository
from src.yangi_avlod.repositories.join_request_rep import YangiAvlodRepository


class DBManager:
    """Unit of work: одна сессия на запрос, репозитории поверх неё."""

    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def __aenter__(self):
        self.session = self.session_factory()

        self.user = UserRepository(self.session)
        self.role = RoleRepository(self.session)
        self.permission = PermissionRepository(self.session)
        self.refresh_token = RefreshTokenRepository(self.session)

        self.bank = BankRepository(self.session)
        self.product = ProductRepository(self.session)
        self.application = ApplicationRepository(self.session)
        self.status_history = StatusHistoryRepository(self.session)
        self.scoring = ScoringAttemptRepository(self.session)
        self.council_assignment = CouncilAssignmentRepository(self.session)
        self.demand_document = DemandDocumentRepository(self.session)
        self.resource_allocation = ResourceAllocationRepository(self.session)
        self.bulletin = BulletinRepository(self.session)
        self.faq = FaqRepository(self.session)
        self.news = NewsRepository(self.session)
        self.website = WebsiteRepository(self.session)
        self.yangi_avlod = YangiAvlodRepository(self.session)
        self.vacancy = VacancyRepository(self.session)
        self.registry = RegistryRepository(self.session)
        self.contract = ContractRepository(self.session)
        self.act = ActRepository(self.session)
        self.hr_department = HrDepartmentRepository(self.session)
        self.hr_position = HrPositionRepository(self.session)
        self.hr_employee = HrEmployeeRepository(self.session)
        self.hr_file = HrEmployeeFileRepository(self.session)
        self.hr_audit = HrAuditLogRepository(self.session)

        return self

    async def __aexit__(self, *args):
        await self.session.rollback()
        await self.session.close()

    async def commit(self):
        await self.session.commit()

    async def rollback(self):
        await self.session.rollback()

    async def flush(self):
        await self.session.flush()
