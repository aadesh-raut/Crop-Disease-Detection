"""Centralized state-machine transition rules for specialist verification and cases."""

from fastapi import HTTPException, status

from backend.models import CaseStatus, UserRole, VerificationStatus

VERIFICATION_TRANSITIONS: dict[VerificationStatus, set[VerificationStatus]] = {
    VerificationStatus.PENDING: {
        VerificationStatus.UNDER_REVIEW,
        VerificationStatus.AI_REVIEWED,
        VerificationStatus.MORE_INFORMATION_REQUIRED,
        VerificationStatus.APPROVED,
        VerificationStatus.REJECTED,
    },
    VerificationStatus.AI_REVIEWED: {
        VerificationStatus.UNDER_REVIEW,
        VerificationStatus.MORE_INFORMATION_REQUIRED,
        VerificationStatus.APPROVED,
        VerificationStatus.REJECTED,
    },
    VerificationStatus.MORE_INFORMATION_REQUIRED: {
        VerificationStatus.UNDER_REVIEW,
        VerificationStatus.APPROVED,
        VerificationStatus.REJECTED,
    },
    VerificationStatus.UNDER_REVIEW: {
        VerificationStatus.MORE_INFORMATION_REQUIRED,
        VerificationStatus.APPROVED,
        VerificationStatus.REJECTED,
    },
    VerificationStatus.APPROVED: {
        VerificationStatus.UNDER_REVIEW,
        VerificationStatus.MORE_INFORMATION_REQUIRED,
        VerificationStatus.REJECTED,
        VerificationStatus.SUSPENDED,
    },
    VerificationStatus.SUSPENDED: {
        VerificationStatus.UNDER_REVIEW,
        VerificationStatus.MORE_INFORMATION_REQUIRED,
        VerificationStatus.APPROVED,
        VerificationStatus.REJECTED,
    },
    VerificationStatus.REJECTED: {
        VerificationStatus.UNDER_REVIEW,
    },
}

CASE_TRANSITIONS_BY_ROLE: dict[UserRole, dict[CaseStatus, set[CaseStatus]]] = {
    UserRole.FARMER: {
        CaseStatus.OPEN: {CaseStatus.CANCELLED},
        CaseStatus.WAITING_FOR_FARMER: {CaseStatus.UNDER_REVIEW},
    },
    UserRole.SPECIALIST: {
        CaseStatus.ACCEPTED: {
            CaseStatus.UNDER_REVIEW,
            CaseStatus.WAITING_FOR_FARMER,
            CaseStatus.RESPONDED,
            CaseStatus.RESOLVED,
        },
        CaseStatus.UNDER_REVIEW: {
            CaseStatus.WAITING_FOR_FARMER,
            CaseStatus.RESPONDED,
            CaseStatus.RESOLVED,
        },
        CaseStatus.WAITING_FOR_FARMER: {
            CaseStatus.UNDER_REVIEW,
            CaseStatus.RESPONDED,
            CaseStatus.RESOLVED,
        },
        CaseStatus.RESPONDED: {
            CaseStatus.UNDER_REVIEW,
            CaseStatus.WAITING_FOR_FARMER,
            CaseStatus.RESOLVED,
        },
        CaseStatus.RESOLVED: {CaseStatus.CLOSED},
    },
    UserRole.ADMIN: {
        CaseStatus.OPEN: {CaseStatus.CANCELLED, CaseStatus.CLOSED},
        CaseStatus.ACCEPTED: {
            CaseStatus.UNDER_REVIEW,
            CaseStatus.WAITING_FOR_FARMER,
            CaseStatus.RESPONDED,
            CaseStatus.RESOLVED,
            CaseStatus.CLOSED,
            CaseStatus.CANCELLED,
        },
        CaseStatus.UNDER_REVIEW: {
            CaseStatus.WAITING_FOR_FARMER,
            CaseStatus.RESPONDED,
            CaseStatus.RESOLVED,
            CaseStatus.CLOSED,
            CaseStatus.CANCELLED,
        },
        CaseStatus.WAITING_FOR_FARMER: {
            CaseStatus.UNDER_REVIEW,
            CaseStatus.RESPONDED,
            CaseStatus.RESOLVED,
            CaseStatus.CLOSED,
            CaseStatus.CANCELLED,
        },
        CaseStatus.RESPONDED: {
            CaseStatus.UNDER_REVIEW,
            CaseStatus.WAITING_FOR_FARMER,
            CaseStatus.RESOLVED,
            CaseStatus.CLOSED,
            CaseStatus.CANCELLED,
        },
        CaseStatus.RESOLVED: {CaseStatus.CLOSED, CaseStatus.UNDER_REVIEW},
        CaseStatus.CLOSED: {CaseStatus.UNDER_REVIEW},
        CaseStatus.CANCELLED: set(),
    },
}


def validate_verification_transition(
    current: VerificationStatus,
    target: VerificationStatus,
    reason: str | None,
) -> None:
    if current == target:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Specialist application is already in status '{current.value}'.",
        )
    allowed = VERIFICATION_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Invalid verification status transition from '{current.value}' "
                f"to '{target.value}'."
            ),
        )
    if target in {
        VerificationStatus.REJECTED,
        VerificationStatus.MORE_INFORMATION_REQUIRED,
        VerificationStatus.SUSPENDED,
    }:
        if not reason or not reason.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"A clear reason is required when setting verification status to "
                    f"'{target.value}'."
                ),
            )


def validate_case_transition(
    role: UserRole,
    current: CaseStatus,
    target: CaseStatus,
) -> None:
    if current == target:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Case is already in status '{current.value}'.",
        )
    allowed = CASE_TRANSITIONS_BY_ROLE.get(role, {}).get(current, set())
    if target not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Role '{role.value}' cannot transition a case from '{current.value}' "
                f"to '{target.value}'."
            ),
        )
