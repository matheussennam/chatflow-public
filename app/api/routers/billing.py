from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_db
from app.core.config import get_settings
from app.core.errors import ValidationAppError
from app.domain.models import PlanTier, User

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/billing",
    tags=["billing"],
)


class CheckoutRequest(BaseModel):
    plan: str


@router.post("/checkout-session")
def create_checkout_session(
    payload: CheckoutRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()

    if not settings.stripe_secret_key:
        raise ValidationAppError(
            message="Pagamento ainda não configurado. Entre em contato pelo WhatsApp.",
            code="stripe_not_configured",
        )

    import stripe

    stripe.api_key = settings.stripe_secret_key

    price_map = {
        "starter": settings.stripe_price_starter,
        "pro": settings.stripe_price_pro,
        "business": settings.stripe_price_business,
    }
    price_id = price_map.get(payload.plan)
    if not price_id:
        raise ValidationAppError(message="Plano inválido", code="invalid_plan")

    # Create or reuse Stripe customer
    if not user.stripe_customer_id:
        customer = stripe.Customer.create(email=user.email, name=user.name)
        user.stripe_customer_id = customer.id
        db.commit()

    checkout = stripe.checkout.Session.create(
        customer=user.stripe_customer_id,
        line_items=[{"price": price_id, "quantity": 1}],
        mode="subscription",
        success_url=f"{settings.app_base_url}?payment=success",
        cancel_url=f"{settings.app_base_url}?payment=cancelled",
        metadata={"user_id": str(user.id), "plan": payload.plan},
    )
    return {"url": checkout.url}


@router.post("/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.stripe_secret_key or not settings.stripe_webhook_secret:
        return {"status": "ignored"}

    import stripe

    stripe.api_key = settings.stripe_secret_key

    body = await request.body()
    sig = request.headers.get("stripe-signature", "")

    try:
        event = stripe.Webhook.construct_event(body, sig, settings.stripe_webhook_secret)
    except (stripe.error.SignatureVerificationError, ValueError) as exc:
        raise ValidationAppError(message="Invalid signature", code="invalid_stripe_sig") from exc

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        user_id = session.get("metadata", {}).get("user_id")
        plan = session.get("metadata", {}).get("plan")
        if user_id and plan:
            user = db.query(User).filter(User.id == user_id).first()
            if user:
                user.plan = PlanTier(plan)
                user.stripe_subscription_id = session.get("subscription")
                user.trial_ends_at = None
                db.commit()
                logger.info("stripe_checkout_completed", extra={"user_id": user_id, "plan": plan})

    elif event["type"] == "customer.subscription.deleted":
        sub = event["data"]["object"]
        user = db.query(User).filter(User.stripe_subscription_id == sub["id"]).first()
        if user:
            user.plan = PlanTier.STARTER
            user.stripe_subscription_id = None
            db.commit()
            logger.info("stripe_subscription_cancelled", extra={"user_id": str(user.id)})

    return {"status": "ok"}


@router.get("/portal-session")
def create_portal_session(user: User = Depends(get_current_user)):
    settings = get_settings()
    if not settings.stripe_secret_key or not user.stripe_customer_id:
        raise ValidationAppError(
            message="Nenhuma assinatura ativa",
            code="no_subscription",
        )

    import stripe

    stripe.api_key = settings.stripe_secret_key

    portal = stripe.billing_portal.Session.create(
        customer=user.stripe_customer_id,
        return_url=settings.app_base_url,
    )
    return {"url": portal.url}
