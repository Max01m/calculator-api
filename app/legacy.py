"""
Устаревший модуль калькулятора (ДЕМО для проверки сканеров, ветка security-demo).

Содержит две намеренные уязвимости. Модуль не подключён к API (в main.py не импортируется),
сканеры анализируют его и без подключения. НЕ переносить в main.
"""
import hashlib

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/legacy", tags=["legacy"])


class LegacyRequest(BaseModel):
    expression: str


@router.post("/calculate")
async def legacy_calculate(req: LegacyRequest):
 
    result = eval(req.expression)


    checksum = hashlib.md5(str(result).encode()).hexdigest()

    return {"result": result, "checksum": checksum}
