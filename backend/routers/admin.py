from fastapi import APIRouter, Depends, Response, status

from auth import create_admin_session, require_admin, revoke_admin_session
from schemas import AdminLoginRequest, AdminLoginResponse

router = APIRouter()


@router.post("/api/admin/login", response_model=AdminLoginResponse)
def admin_login(data: AdminLoginRequest):
    token = create_admin_session(data.password)

    return AdminLoginResponse(access_token=token)


@router.get("/api/admin/session")
def admin_session_check(
    _: str = Depends(require_admin),
):
    return {"authenticated": True}


@router.post(
    "/api/admin/logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
def admin_logout(
    token: str = Depends(require_admin),
):
    revoke_admin_session(token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
