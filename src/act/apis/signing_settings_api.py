from fastapi import APIRouter, Depends

from src.act.schemas.signing_schema import ActSigningSettingsDTO
from src.act.services.signing_settings_service import ActSigningSettingsService
from src.common.dependencies import CurrentUserDep, DBDep, require_superuser
from src.common.responses.response import ResponseBuilder
from src.common.swagger.responses import COMMON_ERRORS, success_example

router = APIRouter(prefix="/act-signing-settings", tags=["Акты: настройки подписи"])

EXAMPLE = {
    "contractor_method": "HAND",
    "approver_method": "HAND",
    "require_contractor_pinfl": False,
    "min_ink_pixels": 40,
    "pad": {
        "ink_colors": ["#1d4ed8", "#0f172a"],
        "pen_width": 2.5,
        "pad_height": 200,
        "min_points": 8,
        "show_animation": True,
        "show_baseline": True,
        "hint_text": None,
    },
    "pdf": {"width_mm": 48, "height_mm": 16, "show_time": True},
    "updated_at": None,
    "updated_by": None,
}


@router.get(
    "",
    summary="Настройки подписи актов",
    description="Нужны холсту подписи, поэтому доступны любому вошедшему пользователю.",
    responses={200: success_example(EXAMPLE), **COMMON_ERRORS},
)
async def get_signing_settings(db: DBDep, user: CurrentUserDep):
    return ResponseBuilder.success(data=await ActSigningSettingsService(db).get())


@router.put(
    "",
    summary="Изменить настройки подписи актов (только Super Admin)",
    dependencies=[Depends(require_superuser)],
    responses={200: success_example(EXAMPLE, "Settings saved."), **COMMON_ERRORS},
)
async def update_signing_settings(data: ActSigningSettingsDTO, db: DBDep, user: CurrentUserDep):
    result = await ActSigningSettingsService(db).update(user, data)
    return ResponseBuilder.success(data=result, message="Settings saved.")


@router.delete(
    "",
    summary="Сбросить настройки подписи актов (только Super Admin)",
    dependencies=[Depends(require_superuser)],
    responses={200: success_example(EXAMPLE, "Settings reset."), **COMMON_ERRORS},
)
async def reset_signing_settings(db: DBDep, user: CurrentUserDep):
    result = await ActSigningSettingsService(db).reset(user)
    return ResponseBuilder.success(data=result, message="Settings reset.")
