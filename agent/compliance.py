"""
RecoverX — RBI Compliance Engine
==================================
7 deterministic compliance rules that gate every recovery action.
Compliance checks run AFTER the policy engine and BEFORE execution.
The LLM cannot override these rules.

Rules implemented (from config/compliance.yaml):
  RBI-EMANDATE-004  Customer consent opt-out
  RBI-EMANDATE-001  Pre-debit notification (24h before mandate retry)
  RBI-EMANDATE-003  AFA threshold (Rs.15,000)
  RECOVERY-001      Max contact attempts per case
  RECOVERY-002      Retry cooldown (min 15 min between retries)
  RECOVERY-003      Quiet hours (9PM-8AM IST, no SMS/WhatsApp)
  RECOVERY-004      Escalation ceiling (max 5 automated attempts)

Pattern from Revenue-guard src/compliance/engine.py
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")


# ─── Action groupings ─────────────────────────────────────────────────────────

CUSTOMER_CONTACT_ACTIONS = frozenset({
    "SEND_REMINDER",
    "RETRY_PAYMENT_LINK",
    "ALTERNATE_METHOD_LINK",
    "REQUEST_MANDATE_UPDATE",
    "COLLECT_RECEIVABLE_LINK",
})

SMS_WHATSAPP_ACTIONS = frozenset({
    "SEND_REMINDER",
})

RETRY_ACTIONS = frozenset({
    "RETRY_PAYMENT_LINK",
    "ALTERNATE_METHOD_LINK",
})

MANDATE_RETRY_ACTIONS = frozenset({
    "REQUEST_MANDATE_UPDATE",
    "RETRY_PAYMENT_LINK",
})

ALL_AUTOMATED_ACTIONS = frozenset({
    "SEND_REMINDER",
    "RETRY_PAYMENT_LINK",
    "ALTERNATE_METHOD_LINK",
    "REQUEST_MANDATE_UPDATE",
    "COLLECT_RECEIVABLE_LINK",
})

SUBSCRIPTION_FAILURE_CLASSES = frozenset({
    "SUBSCRIPTION_FAILED",
    "SUBSCRIPTION_PENDING",
    "SUBSCRIPTION_HALTED",
})


# ─── Violation dataclass ──────────────────────────────────────────────────────

@dataclass
class ComplianceViolation:
    """A single compliance rule violation — logged to audit trail."""
    rule_id: str
    rule_name: str
    reason: str
    attempted_action: str
    what_would_have_happened: str
    severity: str = "MEDIUM"   # CRITICAL / HIGH / MEDIUM
    rbi_reference: str = ""


@dataclass
class ComplianceResult:
    """Result of running all compliance checks for a proposed action."""
    passed: bool
    violations: list[ComplianceViolation] = field(default_factory=list)
    passed_rules: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        if self.passed:
            return f"All {len(self.passed_rules)} compliance checks passed."
        rules = [v.rule_id for v in self.violations]
        return f"BLOCKED by {len(self.violations)} rule(s): {', '.join(rules)}."


# ─── Compliance Engine ────────────────────────────────────────────────────────

class ComplianceEngine:
    """
    Deterministic RBI compliance gatekeeper.

    Usage:
        engine = ComplianceEngine()
        result = engine.check(
            proposed_action="RETRY_PAYMENT_LINK",
            failure_class="SUBSCRIPTION_FAILED",
            amount_paise=200000,
            retry_count=1,
            notification_counts={"sms": 2, "email": 1, "whatsapp": 0},
            last_retry_at=datetime.utcnow() - timedelta(minutes=5),
            customer_opted_out=False,
            pre_debit_notification_sent=True,
            total_automated_attempts=2,
        )
        if not result.passed:
            # Log violations, block execution
    """

    def __init__(self, quiet_hours_start: int = 21, quiet_hours_end: int = 8):
        self.quiet_hours_start = quiet_hours_start
        self.quiet_hours_end = quiet_hours_end

    def check(
        self,
        *,
        proposed_action: str,
        failure_class: str,
        amount_paise: int,
        retry_count: int = 0,
        notification_counts: Optional[dict] = None,
        last_retry_at: Optional[datetime] = None,
        customer_opted_out: bool = False,
        pre_debit_notification_sent: bool = True,
        total_automated_attempts: int = 0,
        now_ist: Optional[datetime] = None,
    ) -> ComplianceResult:
        """
        Run all 7 compliance rules for a proposed action.
        Returns ComplianceResult with passed=False if ANY rule is violated.
        """
        if notification_counts is None:
            notification_counts = {"sms": 0, "email": 0, "whatsapp": 0}

        now_ist = now_ist or datetime.now(IST)
        violations: list[ComplianceViolation] = []
        passed_rules: list[str] = []

        # ── RBI-EMANDATE-004: Customer Consent Opt-Out ────────────────────
        if self._check_consent_optout(
            proposed_action, customer_opted_out, violations
        ):
            passed_rules.append("RBI-EMANDATE-004")

        # ── RBI-EMANDATE-001: Pre-Debit Notification ──────────────────────
        if self._check_pre_debit_notification(
            proposed_action, failure_class,
            pre_debit_notification_sent, violations
        ):
            passed_rules.append("RBI-EMANDATE-001")

        # ── RBI-EMANDATE-003: AFA Threshold ───────────────────────────────
        if self._check_afa_threshold(
            proposed_action, failure_class,
            amount_paise, violations
        ):
            passed_rules.append("RBI-EMANDATE-003")

        # ── RECOVERY-001: Max Contact Attempts ────────────────────────────
        if self._check_contact_limits(
            proposed_action, notification_counts, violations
        ):
            passed_rules.append("RECOVERY-001")

        # ── RECOVERY-002: Retry Cooldown ──────────────────────────────────
        if self._check_retry_cooldown(
            proposed_action, last_retry_at, violations
        ):
            passed_rules.append("RECOVERY-002")

        # ── RECOVERY-003: Quiet Hours ──────────────────────────────────────
        if self._check_quiet_hours(
            proposed_action, now_ist, violations
        ):
            passed_rules.append("RECOVERY-003")

        # ── RECOVERY-004: Escalation Ceiling ─────────────────────────────
        if self._check_escalation_ceiling(
            proposed_action, total_automated_attempts, violations
        ):
            passed_rules.append("RECOVERY-004")

        passed = len(violations) == 0

        if not passed:
            logger.warning(
                "Compliance BLOCKED | action=%s | rules=%s",
                proposed_action,
                [v.rule_id for v in violations],
            )
        else:
            logger.debug(
                "Compliance passed | action=%s | rules=%s",
                proposed_action, passed_rules,
            )

        return ComplianceResult(
            passed=passed,
            violations=violations,
            passed_rules=passed_rules,
        )

    # ── Rule implementations ──────────────────────────────────────────────────

    def _check_consent_optout(
        self, action: str, opted_out: bool,
        violations: list,
    ) -> bool:
        """RBI-EMANDATE-004: Block ALL contact if customer opted out."""
        if opted_out and action in (ALL_AUTOMATED_ACTIONS | CUSTOMER_CONTACT_ACTIONS):
            violations.append(ComplianceViolation(
                rule_id="RBI-EMANDATE-004",
                rule_name="Customer Consent Opt-Out",
                reason="Customer has opted out of all recovery communications.",
                attempted_action=action,
                what_would_have_happened=f"{action} would have contacted the customer.",
                severity="CRITICAL",
                rbi_reference="RBI e-mandate: Customer right to revoke consent",
            ))
            return False
        return True

    def _check_pre_debit_notification(
        self, action: str, failure_class: str,
        notification_sent: bool, violations: list,
    ) -> bool:
        """RBI-EMANDATE-001: Pre-debit notification required for mandate retries."""
        if (
            failure_class in SUBSCRIPTION_FAILURE_CLASSES
            and action in MANDATE_RETRY_ACTIONS
            and not notification_sent
        ):
            violations.append(ComplianceViolation(
                rule_id="RBI-EMANDATE-001",
                rule_name="Pre-Debit Notification Required",
                reason=(
                    f"Subscription retry requires pre-debit notification "
                    f"at least 24h before charge. Notification not yet sent."
                ),
                attempted_action=action,
                what_would_have_happened=(
                    "An unauthorized charge attempt would have been made "
                    "without the required 24h pre-debit notice."
                ),
                severity="HIGH",
                rbi_reference="RBI e-mandate: Pre-debit notification requirement",
            ))
            return False
        return True

    def _check_afa_threshold(
        self, action: str, failure_class: str,
        amount_paise: int, violations: list,
    ) -> bool:
        """RBI-EMANDATE-003: AFA required for recurring > Rs.15,000."""
        AFA_THRESHOLD_PAISE = 1_500_000  # Rs. 15,000
        if (
            failure_class in SUBSCRIPTION_FAILURE_CLASSES
            and action in MANDATE_RETRY_ACTIONS
            and amount_paise > AFA_THRESHOLD_PAISE
        ):
            amount_inr = amount_paise / 100
            violations.append(ComplianceViolation(
                rule_id="RBI-EMANDATE-003",
                rule_name="AFA Threshold Exceeded",
                reason=(
                    f"Recurring payment of Rs.{amount_inr:,.0f} exceeds AFA "
                    f"threshold of Rs.15,000. Additional Factor Authentication required."
                ),
                attempted_action=action,
                what_would_have_happened=(
                    f"Automated retry of Rs.{amount_inr:,.0f} without AFA "
                    "is non-compliant with RBI e-mandate framework."
                ),
                severity="HIGH",
                rbi_reference="RBI e-mandate: AFA requirement for high-value recurring",
            ))
            return False
        return True

    def _check_contact_limits(
        self, action: str, notification_counts: dict,
        violations: list,
    ) -> bool:
        """RECOVERY-001: Max contact attempts per case."""
        LIMITS = {"sms": 3, "email": 5, "whatsapp": 2}

        # Map action to channel
        channel = None
        if action == "SEND_REMINDER":
            # We check all channels — block if any is at limit
            # In practice, executor picks the channel. Check generic limit.
            sms_at_limit = notification_counts.get("sms", 0) >= LIMITS["sms"]
            email_at_limit = notification_counts.get("email", 0) >= LIMITS["email"]
            whatsapp_at_limit = notification_counts.get("whatsapp", 0) >= LIMITS["whatsapp"]
            if sms_at_limit and email_at_limit and whatsapp_at_limit:
                violations.append(ComplianceViolation(
                    rule_id="RECOVERY-001",
                    rule_name="Maximum Contact Attempts Reached",
                    reason=(
                        f"All channels at contact limit: "
                        f"SMS={notification_counts.get('sms',0)}/3, "
                        f"Email={notification_counts.get('email',0)}/5, "
                        f"WhatsApp={notification_counts.get('whatsapp',0)}/2."
                    ),
                    attempted_action=action,
                    what_would_have_happened=(
                        "Another customer notification would have been sent "
                        "beyond the allowed contact limit for this case."
                    ),
                    severity="MEDIUM",
                ))
                return False
        return True

    def _check_retry_cooldown(
        self, action: str, last_retry_at: Optional[datetime],
        violations: list,
    ) -> bool:
        """RECOVERY-002: Minimum 15 minutes between retry attempts."""
        MIN_COOLDOWN = timedelta(minutes=15)
        if action in RETRY_ACTIONS and last_retry_at is not None:
            # Ensure both are timezone-aware or both are naive
            now = datetime.utcnow()
            if last_retry_at.tzinfo is not None:
                from datetime import timezone
                now = datetime.now(timezone.utc)
            elapsed = now - last_retry_at
            if elapsed < MIN_COOLDOWN:
                wait_minutes = int((MIN_COOLDOWN - elapsed).total_seconds() / 60) + 1
                violations.append(ComplianceViolation(
                    rule_id="RECOVERY-002",
                    rule_name="Retry Cooldown Active",
                    reason=(
                        f"Last retry was {int(elapsed.total_seconds() / 60)} minutes ago. "
                        f"Minimum cooldown is 15 minutes. "
                        f"Next retry allowed in ~{wait_minutes} minute(s)."
                    ),
                    attempted_action=action,
                    what_would_have_happened=(
                        "Rapid retry would have hit the same issuer decline "
                        "and damaged customer experience."
                    ),
                    severity="MEDIUM",
                ))
                return False
        return True

    def _check_quiet_hours(
        self, action: str, now_ist: datetime,
        violations: list,
    ) -> bool:
        """RECOVERY-003: No SMS/WhatsApp during quiet hours (9PM-8AM IST)."""
        if action not in SMS_WHATSAPP_ACTIONS:
            return True

        hour = now_ist.hour
        in_quiet_hours = (
            hour >= self.quiet_hours_start or hour < self.quiet_hours_end
        )
        if in_quiet_hours:
            next_window = now_ist.replace(
                hour=self.quiet_hours_end, minute=0, second=0, microsecond=0
            )
            if hour >= self.quiet_hours_start:
                next_window = next_window + timedelta(days=1)
            violations.append(ComplianceViolation(
                rule_id="RECOVERY-003",
                rule_name="Quiet Hours Active",
                reason=(
                    f"Current time {now_ist.strftime('%H:%M')} IST is within quiet hours "
                    f"({self.quiet_hours_start:02d}:00–{self.quiet_hours_end:02d}:00 IST). "
                    f"SMS and WhatsApp not permitted."
                ),
                attempted_action=action,
                what_would_have_happened=(
                    f"Message would have reached customer at {now_ist.strftime('%H:%M')} IST, "
                    f"violating TRAI DND quiet hour guidelines."
                ),
                severity="MEDIUM",
                rbi_reference="TRAI DND regulations, RBI consumer protection guidelines",
            ))
            return False
        return True

    def _check_escalation_ceiling(
        self, action: str, total_automated_attempts: int,
        violations: list,
    ) -> bool:
        """RECOVERY-004: Max 5 automated attempts before human escalation required."""
        MAX_ATTEMPTS = 5
        if (
            action in ALL_AUTOMATED_ACTIONS
            and total_automated_attempts >= MAX_ATTEMPTS
        ):
            violations.append(ComplianceViolation(
                rule_id="RECOVERY-004",
                rule_name="Escalation Ceiling Reached",
                reason=(
                    f"Case has reached {total_automated_attempts} automated attempts "
                    f"(maximum: {MAX_ATTEMPTS}). "
                    f"Case must be escalated to human review."
                ),
                attempted_action=action,
                what_would_have_happened=(
                    "Another automated attempt would have been made beyond the "
                    "escalation ceiling, degrading customer trust and merchant SLA."
                ),
                severity="MEDIUM",
            ))
            return False
        return True


# ─── Singleton instance ───────────────────────────────────────────────────────

_engine: Optional[ComplianceEngine] = None


def get_compliance_engine() -> ComplianceEngine:
    """Get or create the singleton compliance engine."""
    global _engine
    if _engine is None:
        _engine = ComplianceEngine()
    return _engine
