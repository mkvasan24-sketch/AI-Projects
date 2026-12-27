"""HTTP API of the demo shop.  Run with: python -m shop.app"""

import os
import secrets
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .deployments import RollbackError, public
from .service import PaymentService


class Payment(BaseModel):
    amount: float = Field(gt=0, le=1_000_000)
    currency: str = Field(default="INR", pattern="^[A-Z]{3}$")
    email: str = Field(max_length=120)
    note: str = Field(default="", max_length=200)


class Rollback(BaseModel):
    from_version: str


def create_app(data_dir: Path, admin_token: str) -> FastAPI:
    app = FastAPI(title="Demo Shop")
    service = PaymentService(data_dir)
    app.state.service = service

    def require_admin(x_admin_token: str = Header(default="")):
        if not admin_token:
            raise HTTPException(503, "ADMIN_TOKEN is not set, admin actions are disabled")
        if not secrets.compare_digest(x_admin_token.encode(), admin_token.encode()):
            raise HTTPException(401, "Wrong or missing X-Admin-Token")

    @app.post("/pay")
    def pay(payment: Payment):
        if service.pay(**payment.model_dump()):
            return {"status": "ok"}
        # Customers never see internal details.
        return JSONResponse({"message": "Payment failed, try again"}, status_code=502)

    @app.get("/health")
    def health():
        return {"status": "up"}

    @app.get("/metrics")
    def metrics():
        return service.metrics()

    @app.get("/deployments")
    def deployments():
        return service.deployments.history()

    @app.post("/admin/faults/{fault}", dependencies=[Depends(require_admin)])
    def inject(fault: str):
        try:
            service.inject(fault)
        except ValueError as error:
            raise HTTPException(404, str(error))
        return {"injected": fault}

    @app.post("/admin/rollback", dependencies=[Depends(require_admin)])
    def rollback(body: Rollback):
        try:
            return public(service.rollback(body.from_version))
        except RollbackError as error:
            raise HTTPException(409, str(error))

    @app.post("/admin/reset", dependencies=[Depends(require_admin)])
    def reset():
        service.reset()
        return {"reset": True}

    return app


if __name__ == "__main__":
    load_dotenv()
    app = create_app(Path(os.getenv("DATA_DIR", "data")), os.getenv("ADMIN_TOKEN", ""))
    # Listen on this computer only.
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("SHOP_PORT", "8000")),
                log_level="warning")
