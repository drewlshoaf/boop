from enum import StrEnum


class PartyKind(StrEnum):
    INDIVIDUAL = "individual"
    ORGANIZATION = "organization"


class AgentRole(StrEnum):
    BUYER = "buyer"
    SELLER = "seller"


class PropertyStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    UNDER_CONTRACT = "under_contract"
    SOLD = "sold"
    WITHDRAWN = "withdrawn"


class NegotiationStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    AGREEMENT_REACHED = "agreement_reached"
    CLOSED = "closed"
    REJECTED = "rejected"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"


class ParticipantStatus(StrEnum):
    INVITED = "invited"
    ACTIVE = "active"
    WITHDRAWN = "withdrawn"


class ActionKind(StrEnum):
    MAKE_OFFER = "make_offer"
    COUNTER_OFFER = "counter_offer"
    ACCEPT_OFFER = "accept_offer"
    REJECT_OFFER = "reject_offer"
    ASK_QUESTION = "ask_question"
    ANSWER_QUESTION = "answer_question"
    PRODUCE_DOCUMENT = "produce_document"
    WITHDRAW = "withdraw"


class ActionStatus(StrEnum):
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    DECLINED = "declined"
    EXECUTED = "executed"
    FAILED = "failed"


class OfferKind(StrEnum):
    INITIAL = "initial"
    COUNTER = "counter"


class OfferStatus(StrEnum):
    ACTIVE = "active"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"
    WITHDRAWN = "withdrawn"
    EXPIRED = "expired"


class MessageKind(StrEnum):
    QUESTION = "question"
    ANSWER = "answer"
    SYSTEM = "system"


class DocumentKind(StrEnum):
    OFFER_MEMO = "offer_memo"
    NEGOTIATION_SUMMARY = "negotiation_summary"
    TERM_SHEET = "term_sheet"
