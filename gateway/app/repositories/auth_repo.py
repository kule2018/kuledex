"""用户、角色、权限与操作日志的数据访问。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import CurrentUser, permissions_for_roles
from app.models.entities import Department, OperationLog, ProjectMember, Role, User, UserRole


class AuthRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_user_by_username(self, username: str) -> User | None:
        return self.session.scalar(select(User).where(User.username == username, User.is_deleted.is_(False)))

    def get_user(self, user_id: int) -> User | None:
        return self.session.get(User, user_id)

    def roles_for(self, user_id: int) -> list[str]:
        rows = self.session.execute(
            select(Role.code)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user_id, Role.is_deleted.is_(False))
        ).scalars()
        return list(rows)

    def project_ids_for(self, user_id: int) -> list[int]:
        rows = self.session.execute(
            select(ProjectMember.project_id).where(
                ProjectMember.user_id == user_id, ProjectMember.is_deleted.is_(False)
            )
        ).scalars()
        return list(rows)

    def build_current_user(self, user: User) -> CurrentUser:
        roles = self.roles_for(user.id)
        dept_path = ""
        if user.dept_id is not None:
            dept = self.session.get(Department, user.dept_id)
            if dept is not None:
                dept_path = dept.path
        return CurrentUser(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            dept_id=user.dept_id,
            dept_path=dept_path,
            roles=roles,
            project_ids=self.project_ids_for(user.id),
            permissions=permissions_for_roles(roles),
            is_system_account=bool(user.is_system_account),
        )

    def write_operation_log(
        self,
        *,
        operator_id: int | None,
        action: str,
        resource_type: str = "",
        resource_id: str = "",
        before: str = "",
        after: str = "",
        ip: str = "",
        ua: str = "",
        result: str = "success",
    ) -> OperationLog:
        entry = OperationLog(
            operator_id=operator_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            before=before,
            after=after,
            ip=ip,
            ua=ua,
            result=result,
        )
        self.session.add(entry)
        self.session.flush()
        return entry
