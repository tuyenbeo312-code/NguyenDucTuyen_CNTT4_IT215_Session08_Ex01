from fastapi import FastAPI, HTTPException, status, Request
from pydantic import BaseModel, Field
from enum import Enum
from typing import Optional
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from datetime import datetime, date

app = FastAPI()


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "status_code": exc.status_code,
            "error": "Bad Request" if exc.status_code == 400 else "Not Found",
            "message": exc.detail,
            "timestamp": datetime.now().isoformat(),
            "path": request.url.path,
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "statusCode": 422,
            "error": "Validation Error",
            "message": "Dữ liệu đầu vào không hợp lệ.",
            "details": exc.errors(),
            "timestamp": datetime.now().isoformat(),
            "path": request.url.path,
        },
    )


# Class 1: Carriers
class CarrierStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"


class CarrierCreate(BaseModel):
    code: str
    name: str = Field(min_length=3, description="Tối thiểu 3 ký tự")
    max_weight_capacity: int = Field(gt=0, description="Phải lớn hơn 0")
    status: CarrierStatus


# Class 2: Shipment
class ShiftType(str, Enum):
    MORNING = "MORNING"
    AFTERNOON = "AFTERNOON"
    NIGHT = "NIGHT"


class ShipmentCreate(BaseModel):
    carrier_id: int
    order_reference: str
    total_weight: int = Field(gt=0, description="Total_weight phải lớn hơn 0")
    dispatch_date: date
    shift: ShiftType


carriers = [
    {
        "id": 1,
        "code": "GHN",
        "name": "Giao Hang Nhanh",
        "max_weight_capacity": 5000,
        "status": "ACTIVE",
    },
    {
        "id": 2,
        "code": "GHTK",
        "name": "Giao Hang Tiet Kiem",
        "max_weight_capacity": 3000,
        "status": "ACTIVE",
    },
    {
        "id": 3,
        "code": "VTP",
        "name": "Viettel Post",
        "max_weight_capacity": 10000,
        "status": "SUSPENDED",
    },
]

shipments = [
    {
        "id": 1,
        "carrier_id": 1,
        "order_reference": "ORD-2026-001",
        "total_weight": 4200,
        "dispatch_date": date(2026, 7, 1),
        "shift": "MORNING",
    }
]


@app.get("/carriers", status_code=status.HTTP_200_OK)
def get_carriers(
    keyword: Optional[str] = None,
    status_filter: Optional[str] = None,
    min_weight: Optional[int] = None,
):

    result = carriers

    if keyword is not None:
        result = [
            c
            for c in result
            if keyword.lower() in c["code"].lower()
            or keyword.lower() in c["name"].lower()
        ]

    if status_filter is not None:
        result = [c for c in result if c["status"] == status_filter]

    if min_weight is not None:
        result = [c for c in result if c["max_weight_capacity"] >= min_weight]

    return result


@app.post("/carriers", status_code=status.HTTP_201_CREATED)
def create_carriers(payload: CarrierCreate):

    is_duplicate = next((c for c in carriers if c["code"] == payload.code), None)

    if is_duplicate:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mã code đối tác đã tồn tại trong hệ thống.",
        )

    new_carrier = payload.model_dump()
    new_carrier["id"] = max([c["id"] for c in carriers], default=0) + 1

    carriers.append(new_carrier)
    return new_carrier


@app.get("/carriers/{carrier_id}", status_code=status.HTTP_200_OK)
def get_carrier_by_id(carrier_id: int):
    target_carrier = next((c for c in carriers if c["id"] == carrier_id), None)

    if not target_carrier:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Carrier not found"
        )

    return target_carrier


@app.put("/carriers/{carrier_id}", status_code=status.HTTP_200_OK)
def update_carrier(carrier_id: int, payload: CarrierCreate):
    target_carrier = next((c for c in carriers if c["id"] == carrier_id), None)
    if not target_carrier:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Carrier not found"
        )

    is_duplicate = next(
        (c for c in carriers if c["code"] == payload.code and c["id"] != carrier_id),
        None,
    )
    if is_duplicate:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mã code này đã được một đối tác khác sử dụng.",
        )

    update_data = payload.model_dump()
    update_data["id"] = carrier_id
    target_carrier.update(update_data)

    return target_carrier


@app.delete("/carriers/{carrier_id}", status_code=status.HTTP_204_NO_CONTENT)
def del_carrier(carrier_id: int):
    target_carrier = next((c for c in carriers if c["id"] == carrier_id), None)

    if not target_carrier:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Carrier not found"
        )

    carriers.remove(target_carrier)
    return


@app.post("/shipments", status_code=status.HTTP_201_CREATED)
def create_shipments(payload: ShipmentCreate):
    target_carrier = next((c for c in carriers if c["id"] == payload.carrier_id), None)
    if not target_carrier:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy đối tác vận chuyển này.",
        )

    if target_carrier["status"] != CarrierStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Đối tác hiện không trong trạng thái sẵn sàng (ACTIVE).",
        )

    if payload.total_weight > target_carrier["max_weight_capacity"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tải trọng chuyến hàng vượt quá mức cho phép của xe.",
        )

    is_duplicate_schedule = next(
        (
            s
            for s in shipments
            if (
                s["carrier_id"] == payload.carrier_id
                and s["dispatch_date"] == payload.dispatch_date
                and s["shift"] == payload.shift.value
            )
        ),
        None,
    )

    if is_duplicate_schedule:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Đối tác này đã được xếp lịch cho ca làm việc và ngày này rồi.",
        )

    new_shipment = payload.model_dump()
    new_shipment["id"] = max([s["id"] for s in shipments], default=0) + 1

    shipments.append(new_shipment)
    return new_shipment


@app.get("/shipments", status_code=status.HTTP_200_OK)
def get_shipments():
    return shipments
