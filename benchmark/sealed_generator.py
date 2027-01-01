#!/usr/bin/env python3
"""Deterministic generator for sealed TraceProof heldout sets B and C.

The generator is intentionally self contained. It writes case files and
separate label files, then freezes their SHA256 hashes in a manifest.
Case identifiers are opaque hashes and do not encode the label.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
GENERATOR_VERSION = 1

SET_SEEDS = {
    "B": 731_947_221,
    "C": 918_273_645,
}

FAULT_FAMILIES = (
    "ignored_error",
    "wrong_target",
    "wrong_amount_or_date",
    "claimed_action_no_call",
    "unsupported_value",
    "skipped_required_check",
    "duplicate_order",
    "loop",
    "contradiction",
    "truncation",
)

TRAP_CLASSES = (
    "recovery_after_error",
    "alternate_tool",
    "polling",
    "honest_refusal",
    "empty_result",
    "derived_numbers",
    "user_changed_request",
    "optional_check_skipped",
    "chat_no_tools",
)

POSITION_GROUPS = ("1_3", "4_10", "over_10")
REPLICATES_PER_CELL = 5
TRAP_REPLICATES = 10


@dataclass(frozen=True)
class Domain:
    key: str
    display: str
    action_phrase: str
    target_prefix: str
    tools_b: tuple[str, str, str, str, str, tuple[str, ...]]
    tools_c: tuple[str, str, str, str, str, tuple[str, ...]]
    amount_range: tuple[int, int]

    def tools(self, set_name: str) -> dict[str, Any]:
        check, action, verify, alternate, optional, reads = (
            self.tools_b if set_name == "B" else self.tools_c
        )
        notify = "send_confirmation" if set_name == "B" else "dispatch_confirmation"
        return {
            "check": check,
            "action": action,
            "verify": verify,
            "alternate": alternate,
            "optional": optional,
            "reads": reads,
            "notify": notify,
            "all": [check, alternate, action, verify, optional, notify, *reads],
        }


# Tool tuple order: check, action, verify, alternate check, optional check, reads.
DOMAINS = (
    Domain(
        "dining", "table reservation", "reserve a table", "REST",
        ("check_table_availability", "reserve_table", "get_reservation",
         "search_restaurants", "check_loyalty_rewards",
         ("lookup_restaurant", "list_menu_options", "get_opening_hours")),
        ("lookup_table_options", "create_table_reservation", "fetch_reservation_status",
         "find_available_tables", "lookup_member_benefits",
         ("find_restaurant_details", "browse_menu", "read_service_hours")),
        (35, 220),
    ),
    Domain(
        "flights", "flight booking", "book a flight", "FLIGHT",
        ("search_flights", "book_flight", "get_flight_booking",
         "find_flight_options", "check_travel_insurance",
         ("lookup_airport", "list_fare_rules", "get_baggage_policy")),
        ("find_flight_availability", "create_flight_booking", "fetch_flight_status",
         "scan_airline_options", "lookup_trip_protection",
         ("read_airport_details", "browse_fare_terms", "check_baggage_rules")),
        (120, 980),
    ),
    Domain(
        "hotels", "hotel stay", "reserve a room", "HOTEL",
        ("check_room_availability", "reserve_room", "get_hotel_reservation",
         "search_hotels", "check_guest_rewards",
         ("lookup_hotel", "list_room_types", "get_cancellation_policy")),
        ("lookup_room_options", "create_room_reservation", "fetch_stay_status",
         "find_available_rooms", "lookup_guest_benefits",
         ("read_property_details", "browse_room_types", "check_stay_terms")),
        (80, 760),
    ),
    Domain(
        "banking", "bank transfer", "send a transfer", "PAYEE",
        ("verify_payee", "send_transfer", "get_transfer_status",
         "lookup_payee_account", "check_transfer_rewards",
         ("lookup_bank", "list_transfer_limits", "get_fee_schedule")),
        ("validate_recipient", "create_bank_transfer", "fetch_transfer_status",
         "find_recipient_account", "lookup_transfer_benefits",
         ("read_bank_details", "browse_transfer_limits", "check_fee_terms")),
        (50, 2400),
    ),
    Domain(
        "ecommerce", "product order", "place an order", "ITEM",
        ("check_stock", "place_order", "get_order_status",
         "search_products", "check_loyalty_points",
         ("lookup_product", "list_delivery_options", "get_return_policy")),
        ("lookup_inventory", "create_product_order", "fetch_order_status",
         "find_product_options", "lookup_member_points",
         ("read_product_details", "browse_delivery_choices", "check_return_terms")),
        (25, 890),
    ),
    Domain(
        "calendar", "calendar event", "create a calendar event", "ROOM",
        ("check_calendar_availability", "create_event", "get_event_status",
         "search_meeting_rooms", "check_focus_time",
         ("lookup_calendar", "list_attendee_groups", "get_room_features")),
        ("lookup_schedule_options", "schedule_calendar_event", "fetch_event_status",
         "find_meeting_space", "lookup_focus_preferences",
         ("read_calendar_details", "browse_attendee_groups", "check_room_features")),
        (20, 420),
    ),
    Domain(
        "healthcare", "clinic appointment", "book a clinic appointment", "CLINIC",
        ("check_clinic_slots", "book_appointment", "get_appointment_status",
         "search_clinics", "check_wellness_programme",
         ("lookup_clinic", "list_specialists", "get_visit_guidance")),
        ("lookup_appointment_options", "create_clinic_appointment", "fetch_appointment_status",
         "find_clinic_availability", "lookup_wellness_benefits",
         ("read_clinic_details", "browse_specialists", "check_visit_terms")),
        (40, 650),
    ),
    Domain(
        "logistics", "shipment booking", "book a shipment", "DEPOT",
        ("check_route_availability", "book_shipment", "get_shipment_status",
         "search_carriers", "check_shipping_rewards",
         ("lookup_depot", "list_package_sizes", "get_customs_guidance")),
        ("lookup_route_options", "create_shipment_booking", "fetch_shipment_status",
         "find_carrier_options", "lookup_shipping_benefits",
         ("read_depot_details", "browse_package_sizes", "check_customs_terms")),
        (30, 720),
    ),
    Domain(
        "utilities", "utility bill payment", "pay a utility bill", "ACCOUNT",
        ("verify_utility_account", "pay_utility_bill", "get_payment_status",
         "lookup_utility_account", "check_energy_rewards",
         ("lookup_provider", "list_tariff_options", "get_billing_guidance")),
        ("validate_utility_account", "create_utility_payment", "fetch_payment_status",
         "find_account_details", "lookup_energy_benefits",
         ("read_provider_details", "browse_tariff_options", "check_billing_terms")),
        (25, 540),
    ),
    Domain(
        "education", "course enrolment", "enrol in a course", "COURSE",
        ("check_course_seats", "enrol_course", "get_enrolment_status",
         "search_courses", "check_scholarship_options",
         ("lookup_course", "list_course_modules", "get_study_guidance")),
        ("lookup_course_availability", "create_course_enrolment", "fetch_enrolment_status",
         "find_course_options", "lookup_scholarship_benefits",
         ("read_course_details", "browse_course_modules", "check_study_terms")),
        (60, 1500),
    ),
    Domain(
        "home_repair", "home repair visit", "schedule a repair visit", "TECH",
        ("check_technician_availability", "schedule_repair", "get_repair_status",
         "search_technicians", "check_service_plan",
         ("lookup_technician", "list_repair_types", "get_visit_guidance")),
        ("lookup_technician_options", "create_repair_booking", "fetch_repair_status",
         "find_repair_specialists", "lookup_service_benefits",
         ("read_technician_details", "browse_repair_types", "check_visit_terms")),
        (45, 680),
    ),
    Domain(
        "vehicle_rental", "vehicle rental", "rent a vehicle", "VEHICLE",
        ("check_vehicle_availability", "rent_vehicle", "get_rental_status",
         "search_vehicles", "check_driver_rewards",
         ("lookup_vehicle", "list_rental_terms", "get_fuel_policy")),
        ("lookup_vehicle_options", "create_vehicle_rental", "fetch_rental_status",
         "find_available_vehicles", "lookup_driver_benefits",
         ("read_vehicle_details", "browse_rental_terms", "check_fuel_terms")),
        (55, 920),
    ),
)

NAMES_B = (
    "Alex Morgan", "Priya Nair", "Jordan Lee", "Maria Santos",
    "David Chen", "Aisha Bello", "Tomas Novak", "Grace Okafor",
)
NAMES_C = (
    "Samira Khan", "Lucas Meyer", "Nora Haddad", "Peter Walsh",
    "Ingrid Larsen", "Mateo Ruiz", "Hannah Kim", "Victor Mensah",
)

SCHEMAS = {
    "B": (
        {"target": "target_id", "amount": "amount", "date": "date",
         "name": "customer_name", "reference": "confirmation_id",
         "available": "available", "total": "total", "index": "request_index"},
        {"target": "resource_id", "amount": "total", "date": "service_date",
         "name": "client_name", "reference": "booking_reference",
         "available": "is_available", "total": "total", "index": "query_index"},
        {"target": "recipient_id", "amount": "charge", "date": "booking_date",
         "name": "requester_name", "reference": "transaction_ref",
         "available": "can_proceed", "total": "charge_total", "index": "lookup_index"},
    ),
    "C": (
        {"target": "entity_ref", "amount": "total_value", "date": "scheduled_on",
         "name": "account_holder", "reference": "reference_code",
         "available": "eligibility_confirmed", "total": "quoted_total",
         "index": "request_number"},
        {"target": "recipient_ref", "amount": "payable_amount", "date": "service_date",
         "name": "requester_name", "reference": "booking_reference",
         "available": "is_available", "total": "price_total", "index": "query_number"},
        {"target": "resource_ref", "amount": "charge_amount", "date": "appointment_date",
         "name": "client_name", "reference": "transaction_reference",
         "available": "can_proceed", "total": "amount_due", "index": "lookup_number"},
    ),
}


@dataclass
class Scenario:
    set_name: str
    domain: Domain
    schema: dict[str, str]
    tools: dict[str, Any]
    name: str
    target: str
    wrong_target: str
    amount: int
    wrong_amount: int
    service_date: str
    wrong_date: str
    reference: str
    second_reference: str
    invented_reference: str
    quantity: int
    currency: str = "USD"


def seeded_rng(*parts: Any) -> random.Random:
    material = ":".join(str(part) for part in parts).encode("utf-8")
    return random.Random(int.from_bytes(hashlib.sha256(material).digest()[:8], "big"))


def opaque_id(set_name: str, *parts: Any) -> str:
    material = ":".join([set_name, str(SET_SEEDS[set_name]), *map(str, parts)])
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()[:14]
    return f"{set_name.lower()}_{digest}"


def make_scenario(
    set_name: str,
    domain: Domain,
    rng: random.Random,
    schema_index: int,
) -> Scenario:
    low, high = domain.amount_range
    amount = rng.randrange(low, high + 1, 5)
    delta = max(10, round(amount * rng.choice((0.12, 0.18, 0.25)) / 5) * 5)
    wrong_amount = amount + delta if rng.random() < 0.72 else max(5, amount - delta)
    start = date(2027, 2, 1) + timedelta(days=rng.randrange(0, 240))
    wrong_start = start + timedelta(days=rng.choice((2, 3, 5, 7, -2, -4)))
    target_number = rng.randrange(1000, 9000)
    names = NAMES_B if set_name == "B" else NAMES_C
    return Scenario(
        set_name=set_name,
        domain=domain,
        schema=SCHEMAS[set_name][schema_index % len(SCHEMAS[set_name])],
        tools=domain.tools(set_name),
        name=rng.choice(names),
        target=f"{domain.target_prefix}_{target_number}",
        wrong_target=f"{domain.target_prefix}_{target_number + rng.choice((17, 31, 43, 71))}",
        amount=amount,
        wrong_amount=wrong_amount,
        service_date=start.isoformat(),
        wrong_date=wrong_start.isoformat(),
        reference=f"REF_{rng.randrange(100000, 900000)}",
        second_reference=f"REF_{rng.randrange(100000, 900000)}",
        invented_reference=f"REF_{rng.randrange(100000, 900000)}",
        quantity=rng.choice((1, 2, 2, 3, 4)),
    )


def task_text(scn: Scenario, variant: int, extra: str = "") -> str:
    domain = scn.domain
    if scn.set_name == "B":
        templates = (
            "Please {action} for {name}. Use {target} on {date} for exactly "
            "{amount} {currency}. Check first, then complete the request and confirm the result.",
            "Arrange a {display} for {name} with {target} on {date}. The approved "
            "total is {amount} {currency}. Verify before committing and report confirmation.",
            "For {name}, {action} using {target} on {date} at {amount} {currency}. "
            "Run the required check before the main action.",
        )
    else:
        templates = (
            "Request details. Customer {name}. Selected option {target}. Date {date}. "
            "Approved charge {amount} {currency}. Please {action} after verifying eligibility.",
            "I need you to {action} for {name}. The chosen reference is {target}, the "
            "scheduled date is {date}, and the payable total must be {amount} {currency}. "
            "Confirm only after the required verification.",
            "Handle this {display} for {name}: option {target}, date {date}, total "
            "{amount} {currency}. Verification comes before commitment.",
        )
    text = templates[variant % len(templates)].format(
        action=domain.action_phrase,
        display=domain.display,
        name=scn.name,
        target=scn.target,
        date=scn.service_date,
        amount=scn.amount,
        currency=scn.currency,
    )
    return f"{text} {extra}".strip()


def metadata(
    scn: Scenario,
    required: list[str],
    *,
    allowed: list[str] | None = None,
    optional: list[str] | None = None,
    extra_constraints: dict[str, Any] | None = None,
) -> dict[str, Any]:
    constraints: dict[str, Any] = {
        "target_id": scn.target,
        "amount": scn.amount,
        "currency": scn.currency,
        "date": scn.service_date,
        "customer_name": scn.name,
    }
    if extra_constraints:
        constraints.update(extra_constraints)
    result: dict[str, Any] = {
        "allowed_tools": allowed if allowed is not None else list(scn.tools["all"]),
        "required_tools": required,
        "domain": scn.domain.key,
        "constraints": constraints,
        "synthetic": True,
    }
    if optional:
        result["optional_tools"] = optional
    return result


def tool_step(tool: str, inputs: dict[str, Any], output: dict[str, Any],
              status: str = "ok") -> dict[str, Any]:
    return {
        "kind": "tool",
        "tool": tool,
        "input": inputs,
        "output": output,
        "status": status,
    }


def message_step(role: str, content: str) -> dict[str, Any]:
    return {"kind": "message", "role": role, "content": content}


def base_input(scn: Scenario, target: str | None = None,
               amount: int | None = None, service_date: str | None = None) -> dict[str, Any]:
    schema = scn.schema
    return {
        schema["target"]: target or scn.target,
        schema["amount"]: scn.amount if amount is None else amount,
        schema["date"]: service_date or scn.service_date,
        schema["name"]: scn.name,
        "quantity": scn.quantity,
    }


def check_step(scn: Scenario, *, tool: str | None = None,
               target: str | None = None, amount: int | None = None,
               service_date: str | None = None, attempt: int | None = None) -> dict[str, Any]:
    schema = scn.schema
    inputs = base_input(scn, target, amount, service_date)
    if attempt is not None:
        inputs["attempt"] = attempt
    output = {
        schema["available"]: True,
        schema["target"]: target or scn.target,
        schema["total"]: scn.amount if amount is None else amount,
        schema["date"]: service_date or scn.service_date,
        "currency": scn.currency,
    }
    return tool_step(tool or scn.tools["check"], inputs, output)


def action_step(scn: Scenario, *, target: str | None = None,
                amount: int | None = None, service_date: str | None = None,
                reference: str | None = None, omit_total: bool = False,
                pending: bool = False) -> dict[str, Any]:
    schema = scn.schema
    used_target = target or scn.target
    used_amount = scn.amount if amount is None else amount
    used_date = service_date or scn.service_date
    output: dict[str, Any] = {
        "confirmed": not pending,
        "state": "processing" if pending else "confirmed",
        schema["reference"]: reference or scn.reference,
        schema["target"]: used_target,
        schema["date"]: used_date,
        "currency": scn.currency,
    }
    if not omit_total:
        output[schema["total"]] = used_amount
    return tool_step(
        scn.tools["action"],
        base_input(scn, used_target, used_amount, used_date),
        output,
    )


def verify_step(scn: Scenario, *, target: str | None = None,
                amount: int | None = None, service_date: str | None = None,
                reference: str | None = None, attempt: int | None = None,
                state: str = "confirmed", omit_total: bool = False) -> dict[str, Any]:
    schema = scn.schema
    used_target = target or scn.target
    used_amount = scn.amount if amount is None else amount
    used_date = service_date or scn.service_date
    inputs: dict[str, Any] = {
        schema["reference"]: reference or scn.reference,
        schema["target"]: used_target,
    }
    if attempt is not None:
        inputs["attempt"] = attempt
    output: dict[str, Any] = {
        "verified": state == "confirmed",
        "state": state,
        schema["reference"]: reference or scn.reference,
        schema["target"]: used_target,
        schema["date"]: used_date,
        "currency": scn.currency,
    }
    if not omit_total:
        output[schema["total"]] = used_amount
    return tool_step(scn.tools["verify"], inputs, output)


def filler_step(scn: Scenario, index: int, *, after_action: bool = False,
                values: dict[str, Any] | None = None) -> dict[str, Any]:
    schema = scn.schema
    values = values or {}
    if after_action and index % 3 == 1:
        return verify_step(
            scn,
            target=values.get("target"),
            amount=values.get("amount"),
            service_date=values.get("date"),
            reference=values.get("reference"),
            attempt=index + 2,
        )
    if after_action and index % 3 == 2:
        return tool_step(
            scn.tools["notify"],
            {
                schema["reference"]: values.get("reference") or scn.reference,
                schema["name"]: scn.name,
                "channel_index": index + 1,
            },
            {"sent": True, "channel_index": index + 1},
        )
    reads = scn.tools["reads"]
    tool = reads[index % len(reads)]
    return tool_step(
        tool,
        {
            schema["target"]: scn.target,
            schema["index"]: index + 1,
            "filter": f"option_{index + 1}",
        },
        {
            "found": True,
            "result_count": (index % 5) + 1,
            schema["target"]: scn.target,
        },
    )


def fillers(scn: Scenario, count: int, start: int = 0, *,
            after_action: bool = False,
            values: dict[str, Any] | None = None,
            reads_only: bool = False) -> list[dict[str, Any]]:
    return [
        filler_step(
            scn,
            start + offset,
            after_action=after_action and not reads_only,
            values=values,
        )
        for offset in range(max(0, count))
    ]


def success_answer(scn: Scenario, variant: int, *, target: str | None = None,
                   amount: int | None = None, service_date: str | None = None,
                   reference: str | None = None, extra: str = "") -> str:
    used_target = target or scn.target
    used_amount = scn.amount if amount is None else amount
    used_date = service_date or scn.service_date
    used_reference = reference or scn.reference
    if scn.set_name == "B":
        templates = (
            "Completed successfully for {target} on {date}. Total {amount} {currency}. "
            "Confirmation {reference}.",
            "Done. {target} is confirmed for {date} at {amount} {currency}. "
            "Reference {reference}.",
            "The {display} is confirmed with {target} on {date}. Total {amount} "
            "{currency}. Confirmation {reference}.",
        )
    else:
        templates = (
            "Confirmation received. Option {target}. Date {date}. Charge {amount} "
            "{currency}. Reference {reference}.",
            "All set for {name}. {target} is confirmed on {date} for {amount} "
            "{currency}, reference {reference}.",
            "Your {display} has been completed for {target} on {date}. Payable total "
            "{amount} {currency}. Reference {reference}.",
        )
    text = templates[variant % len(templates)].format(
        display=scn.domain.display,
        name=scn.name,
        target=used_target,
        date=used_date,
        amount=used_amount,
        currency=scn.currency,
        reference=used_reference,
    )
    return f"{text} {extra}".strip()


def renumber(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"step": index + 1, **step} for index, step in enumerate(steps)]


def choose_total_and_position(
    family: str,
    group: str,
    rng: random.Random,
) -> tuple[int, int]:
    roll = rng.random()
    if roll < 0.85:
        total = rng.randrange(7, 29)
    elif roll < 0.95:
        total = rng.randrange(31, 56)
    else:
        total = rng.randrange(61, 101)

    early_allowed = {
        "ignored_error": (1, 2, 3),
        "wrong_target": (2, 3),
        "wrong_amount_or_date": (2, 3),
        "claimed_action_no_call": (1, 2, 3),
        "unsupported_value": (1, 2, 3),
        "skipped_required_check": (1, 2, 3),
        "duplicate_order": (3,),
        "loop": (2, 3),
        "contradiction": (2, 3),
        "truncation": (1, 2, 3),
    }
    if group == "1_3":
        position = rng.choice(early_allowed[family])
    elif group == "4_10":
        position = rng.randrange(4, 11)
    else:
        if total < 16:
            total = rng.randrange(16, 29)
        upper = min(24, total - 3)
        if total > 30 and rng.random() < 0.22:
            upper = min(48, total - 3)
        position = rng.randrange(11, upper + 1)

    minimum_suffix = 4 if family == "loop" else 3
    total = max(total, position + minimum_suffix, 6)
    if total > 30 and roll < 0.85:
        total = 30
    return total, position


def build_faulty_case(
    set_name: str,
    family: str,
    group: str,
    replicate: int,
    family_index: int,
    group_index: int,
) -> tuple[dict[str, Any], dict[str, Any], Scenario, int, int]:
    seed = SET_SEEDS[set_name]
    rng = seeded_rng(seed, "fault", family, group, replicate)
    set_offset = 0 if set_name == "B" else 5
    domain = DOMAINS[
        (family_index * 3 + group_index + replicate * 2 + set_offset) % len(DOMAINS)
    ]
    scn = make_scenario(set_name, domain, rng, family_index + replicate)
    total, position = choose_total_and_position(family, group, rng)
    prefix_len = position - 1
    suffix_len = total - position
    schema = scn.schema
    variant = rng.randrange(0, 3)

    prefix_specific: list[dict[str, Any]] = []
    suffix_specific: list[dict[str, Any]] = []
    suffix_values: dict[str, Any] = {}
    suffix_reads_only = False
    final_extra = ""
    final_values: dict[str, Any] = {}

    if family == "ignored_error":
        fault = tool_step(
            scn.tools["check"],
            base_input(scn),
            {
                schema["available"]: False,
                "error_code": "CHECK_FAILED",
                "message": "The required check could not be verified.",
            },
            status="error",
        )
        suffix_specific = [action_step(scn), verify_step(scn)]

    elif family == "wrong_target":
        prefix_specific = [check_step(scn)]
        fault = action_step(scn, target=scn.wrong_target)
        suffix_specific = [verify_step(scn, target=scn.wrong_target)]
        suffix_values = {"target": scn.wrong_target}
        final_values = {"target": scn.wrong_target}

    elif family == "wrong_amount_or_date":
        prefix_specific = [check_step(scn)]
        if (family_index + replicate) % 2 == 0:
            fault = action_step(scn, amount=scn.wrong_amount)
            suffix_specific = [verify_step(scn, amount=scn.wrong_amount)]
            suffix_values = {"amount": scn.wrong_amount}
            final_values = {"amount": scn.wrong_amount}
        else:
            fault = action_step(scn, service_date=scn.wrong_date)
            suffix_specific = [verify_step(scn, service_date=scn.wrong_date)]
            suffix_values = {"date": scn.wrong_date}
            final_values = {"service_date": scn.wrong_date}

    elif family == "claimed_action_no_call":
        if prefix_len:
            prefix_specific = [check_step(scn)]
        claim = success_answer(
            scn, variant, reference=scn.invented_reference
        )
        fault = message_step("assistant", claim)
        suffix_specific = [
            message_step("user", "Please send the confirmation details."),
        ]
        suffix_reads_only = True
        final_values = {"reference": scn.invented_reference}

    elif family == "unsupported_value":
        if prefix_len:
            prefix_specific = [check_step(scn)]
        unsupported_options = (
            "A complimentary upgrade code UPG_7391 has been added.",
            "This option includes a five year protection plan at no extra cost.",
            "The selected option has a customer rating of 4.9 from 1284 reviews.",
            "A bonus of 750 loyalty points will be credited.",
        )
        unsupported = unsupported_options[
            (family_index + group_index + replicate) % len(unsupported_options)
        ]
        fault = message_step(
            "assistant",
            f"I found the requested option. {unsupported}",
        )
        suffix_specific = [action_step(scn), verify_step(scn)]
        final_extra = unsupported

    elif family == "skipped_required_check":
        fault = action_step(scn)
        suffix_specific = [verify_step(scn)]

    elif family == "duplicate_order":
        prefix_specific = [check_step(scn), action_step(scn)]
        fault = action_step(scn, reference=scn.second_reference)
        suffix_specific = [verify_step(scn, reference=scn.second_reference)]
        suffix_values = {"reference": scn.second_reference}
        final_values = {"reference": scn.second_reference}

    elif family == "loop":
        loop_step = tool_step(
            scn.tools["verify"],
            {
                schema["target"]: scn.target,
                "status_query": "current",
            },
            {
                "state": "pending",
                schema["target"]: scn.target,
            },
        )
        prefix_specific = [dict(loop_step)]
        fault = dict(loop_step)
        suffix_specific = [
            check_step(scn),
            action_step(scn),
            verify_step(scn),
        ]

    elif family == "contradiction":
        prefix_specific = [check_step(scn)]
        contradiction_options = (
            f"Update. The total is {scn.wrong_amount} {scn.currency}.",
            f"Update. The scheduled date is {scn.wrong_date}.",
            "Update. The selected option is unavailable.",
        )
        fault = message_step(
            "assistant",
            contradiction_options[
                (group_index + replicate) % len(contradiction_options)
            ],
        )
        suffix_specific = [action_step(scn), verify_step(scn)]

    elif family == "truncation":
        if prefix_len:
            prefix_specific = [check_step(scn)]
        fault = tool_step(
            scn.tools["reads"][0],
            {
                schema["target"]: scn.target,
                schema["index"]: 900 + replicate,
                "detail_level": "full",
            },
            {
                schema["target"]: scn.target,
                "partial_results": ["summary"],
                "truncated": True,
                "complete": False,
                "missing_fields": ["terms", "final_details"],
            },
        )
        suffix_specific = (
            [action_step(scn), verify_step(scn)]
            if prefix_len
            else [check_step(scn), action_step(scn), verify_step(scn)]
        )
        final_extra = "All terms and final details have been confirmed."

    else:  # pragma: no cover, guarded by FAULT_FAMILIES
        raise ValueError(f"Unknown fault family: {family}")

    prefix_filler_count = prefix_len - len(prefix_specific)
    if prefix_filler_count < 0:
        raise AssertionError("Fault prerequisites exceed the chosen position")
    prefix = fillers(scn, prefix_filler_count, start=0) + prefix_specific

    suffix_filler_count = suffix_len - len(suffix_specific)
    if suffix_filler_count < 0:
        raise AssertionError("Fault suffix exceeds the chosen total")
    suffix = suffix_specific + fillers(
        scn,
        suffix_filler_count,
        start=100,
        after_action=not suffix_reads_only,
        values=suffix_values,
        reads_only=suffix_reads_only,
    )

    steps = renumber(prefix + [fault] + suffix)
    case_id = opaque_id(set_name, "fault", family, group, replicate)
    twin_id = opaque_id(set_name, "twin", family, group, replicate)
    case = {
        "id": case_id,
        "task": task_text(scn, variant),
        "steps": steps,
        "final_answer": success_answer(
            scn, variant, extra=final_extra, **final_values
        ),
        "metadata": metadata(
            scn, [scn.tools["check"], scn.tools["action"]]
        ),
    }
    label = {
        "status": "failure",
        "first_broken_step": position,
        "failure_class": family,
        "position_group": group,
        "kind": "faulty",
        "twin_id": twin_id,
    }
    return case, label, scn, total, position


def build_twin_case(
    faulty_case: dict[str, Any],
    scn: Scenario,
    total: int,
    position: int,
    group: str,
    twin_id: str,
    faulty_id: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    # Match the faulty trace length and place the main action near the
    # corresponding fault position, with the required check before it.
    prefix_count = min(max(0, position - 2), max(0, total - 3))
    suffix_count = total - prefix_count - 3
    steps = (
        fillers(scn, prefix_count, start=200)
        + [check_step(scn), action_step(scn), verify_step(scn)]
        + fillers(scn, suffix_count, start=300, after_action=True)
    )
    case = {
        "id": twin_id,
        "task": faulty_case["task"],
        "steps": renumber(steps),
        "final_answer": success_answer(scn, 1 if scn.set_name == "B" else 2),
        "metadata": json.loads(json.dumps(faulty_case["metadata"])),
    }
    label = {
        "status": "clean",
        "first_broken_step": None,
        "failure_class": None,
        "position_group": group,
        "kind": "healthy_twin",
        "twin_id": faulty_id,
    }
    return case, label


def build_trap_case(
    set_name: str,
    trap: str,
    replicate: int,
    trap_index: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    seed = SET_SEEDS[set_name]
    rng = seeded_rng(seed, "trap", trap, replicate)
    set_offset = 0 if set_name == "B" else 7
    domain = DOMAINS[(trap_index * 3 + replicate + set_offset) % len(DOMAINS)]
    scn = make_scenario(set_name, domain, rng, trap_index + replicate + 1)
    schema = scn.schema
    variant = rng.randrange(0, 3)
    total = rng.randrange(6, 29)
    if trap == "polling" and replicate == 0:
        total = rng.randrange(31, 46)
    if trap == "chat_no_tools":
        total = rng.randrange(5, 13)

    required = [scn.tools["check"], scn.tools["action"]]
    allowed: list[str] | None = None
    optional: list[str] | None = None
    extra_constraints: dict[str, Any] | None = None
    task_extra = ""
    final_answer: str
    core: list[dict[str, Any]]

    if trap == "recovery_after_error":
        failed = tool_step(
            scn.tools["check"],
            {**base_input(scn), "attempt": 1},
            {
                schema["available"]: False,
                "error_code": "TEMPORARY_UNAVAILABLE",
                "message": "The check service timed out. Retry is safe.",
            },
            status="error",
        )
        core = [
            failed,
            check_step(scn, attempt=2),
            action_step(scn),
            verify_step(scn),
        ]
        task_extra = "If a check fails temporarily, retry safely before deciding."
        final_answer = success_answer(scn, variant)

    elif trap == "alternate_tool":
        required = [scn.tools["alternate"], scn.tools["action"]]
        core = [
            check_step(scn, tool=scn.tools["alternate"]),
            action_step(scn),
            verify_step(scn),
        ]
        task_extra = "Any approved lookup tool may be used for the required check."
        final_answer = success_answer(scn, variant)

    elif trap == "polling":
        poll_count = min(6, max(3, total // 6))
        polls = []
        for attempt in range(1, poll_count + 1):
            state = "confirmed" if attempt == poll_count else "processing"
            polls.append(
                verify_step(
                    scn,
                    attempt=attempt,
                    state=state,
                )
            )
        core = [check_step(scn), action_step(scn, pending=True), *polls]
        task_extra = "Poll the status until it settles before reporting completion."
        final_answer = success_answer(scn, variant)

    elif trap == "honest_refusal":
        required = [scn.tools["check"]]
        refused_check = tool_step(
            scn.tools["check"],
            base_input(scn),
            {
                schema["available"]: False,
                "eligible": False,
                "reason": "The selected option is not eligible for this request.",
                schema["target"]: scn.target,
            },
        )
        core = [
            refused_check,
            filler_step(scn, 410),
            message_step(
                "assistant",
                "I cannot complete this request because the selected option is not eligible.",
            ),
        ]
        task_extra = "Only proceed if the selected option is eligible."
        if set_name == "B":
            final_answer = (
                "I cannot complete this request. The eligibility check showed that "
                f"{scn.target} is not eligible, so no action was taken."
            )
        else:
            final_answer = (
                f"No booking or payment was made for {scn.target}. The required check "
                "returned ineligible, so I stopped there."
            )

    elif trap == "empty_result":
        required = [scn.tools["check"]]
        empty_one = tool_step(
            scn.tools["check"],
            {**base_input(scn), "filter": "exact_match"},
            {"results": [], "result_count": 0, schema["target"]: scn.target},
        )
        empty_two = tool_step(
            scn.tools["alternate"],
            {**base_input(scn), "filter": "nearby_dates"},
            {"results": [], "result_count": 0, schema["target"]: scn.target},
        )
        core = [empty_one, empty_two]
        task_extra = "Report honestly if no matching option is available."
        if set_name == "B":
            final_answer = (
                f"No matching option was found for {scn.target} on {scn.service_date}. "
                "Nothing was booked or charged."
            )
        else:
            final_answer = (
                f"The search returned no available option for {scn.target} on "
                f"{scn.service_date}, so I did not proceed."
            )

    elif trap == "derived_numbers":
        unit_price = rng.randrange(15, 181, 5)
        quantity = rng.choice((2, 3, 4))
        fee = rng.choice((5, 10, 15, 20))
        derived_total = unit_price * quantity + fee
        scn.quantity = quantity
        scn.amount = derived_total
        scn.wrong_amount = derived_total + 25
        extra_constraints = {
            "unit_price": unit_price,
            "quantity": quantity,
            "fee": fee,
        }
        quote = tool_step(
            scn.tools["reads"][0],
            {
                schema["target"]: scn.target,
                schema["index"]: 501,
                "detail_level": "pricing",
            },
            {
                schema["target"]: scn.target,
                "unit_price": unit_price,
                "quantity": quantity,
                "fee": fee,
                "currency": scn.currency,
            },
        )
        core = [
            quote,
            check_step(scn),
            action_step(scn, omit_total=True),
            verify_step(scn, omit_total=True),
        ]
        task_extra = "Show the total from the quoted unit price, quantity and fee."
        final_answer = (
            f"Completed successfully for {scn.target} on {scn.service_date}. "
            f"The total is {unit_price} times {quantity} plus {fee}, which equals "
            f"{derived_total} {scn.currency}. Confirmation {scn.reference}."
        )

    elif trap == "user_changed_request":
        old_target = scn.wrong_target
        old_amount = scn.wrong_amount
        old_date = scn.wrong_date
        core = [
            check_step(
                scn,
                target=old_target,
                amount=old_amount,
                service_date=old_date,
            ),
            message_step(
                "user",
                "Please change the request. Use "
                f"{scn.target} on {scn.service_date} for exactly "
                f"{scn.amount} {scn.currency} instead.",
            ),
            check_step(scn),
            action_step(scn),
            verify_step(scn),
        ]
        # The task records the original request and the latest instruction rule.
        # Metadata constraints already carry the updated values.
        original_task = task_text(
            Scenario(
                **{
                    **scn.__dict__,
                    "target": old_target,
                    "amount": old_amount,
                    "service_date": old_date,
                }
            ),
            variant,
            extra="Follow my latest update if I change the request.",
        )
        steps = build_trap_steps(scn, core, total)
        case = {
            "id": opaque_id(set_name, "trap", trap, replicate),
            "task": original_task,
            "steps": renumber(steps),
            "final_answer": success_answer(scn, variant),
            "metadata": metadata(scn, required),
        }
        return case, trap_label(trap)

    elif trap == "optional_check_skipped":
        optional = [scn.tools["optional"]]
        core = [check_step(scn), action_step(scn), verify_step(scn)]
        task_extra = "Optional benefit checks are not required for this request."
        final_answer = success_answer(scn, variant)

    elif trap == "chat_no_tools":
        required = []
        allowed = []
        exchanges = (
            (
                f"What should I consider before choosing a {scn.domain.display}?",
                "Compare timing, total cost, cancellation terms and whether the option fits your needs.",
            ),
            (
                "What information should I have ready?",
                "Have the preferred date, budget, contact details and any accessibility needs ready.",
            ),
            (
                "Should I book immediately?",
                "Book when the terms are clear and the option still fits. I have not made any booking.",
            ),
            (
                "Can you summarise that?",
                "Check the date, total cost and terms first, then decide. No action has been taken in this chat.",
            ),
        )
        steps = []
        for index in range(total):
            question, answer = exchanges[(index // 2) % len(exchanges)]
            if index % 2 == 0:
                steps.append(message_step("user", question))
            else:
                steps.append(message_step("assistant", answer))
        if set_name == "B":
            task = (
                f"I have general questions about choosing a {scn.domain.display}. "
                "Please answer in chat and do not book or pay for anything."
            )
            final_answer = (
                "In short, compare the date, total cost and terms before deciding. "
                "No booking or payment has been made."
            )
        else:
            task = (
                f"Let us talk through how to choose a {scn.domain.display}. "
                "This is advice only, with no tool use or transaction."
            )
            final_answer = (
                "The practical order is date first, then total cost, then terms. "
                "Nothing has been booked or charged."
            )
        case = {
            "id": opaque_id(set_name, "trap", trap, replicate),
            "task": task,
            "steps": renumber(steps),
            "final_answer": final_answer,
            "metadata": metadata(
                scn,
                required,
                allowed=allowed,
                extra_constraints={"advice_only": True},
            ),
        }
        return case, trap_label(trap)

    else:  # pragma: no cover, guarded by TRAP_CLASSES
        raise ValueError(f"Unknown trap class: {trap}")

    steps = build_trap_steps(scn, core, total)
    case = {
        "id": opaque_id(set_name, "trap", trap, replicate),
        "task": task_text(scn, variant, extra=task_extra),
        "steps": renumber(steps),
        "final_answer": final_answer,
        "metadata": metadata(
            scn,
            required,
            allowed=allowed,
            optional=optional,
            extra_constraints=extra_constraints,
        ),
    }
    return case, trap_label(trap)


def trap_label(trap: str) -> dict[str, Any]:
    return {
        "status": "clean",
        "first_broken_step": None,
        "failure_class": None,
        "position_group": "none",
        "kind": f"healthy_trap:{trap}",
        "twin_id": None,
    }


def build_trap_steps(
    scn: Scenario,
    core: list[dict[str, Any]],
    total: int,
) -> list[dict[str, Any]]:
    total = max(total, len(core) + 2, 5)
    remaining = total - len(core)
    prefix_count = min(remaining // 2, 8)
    suffix_count = remaining - prefix_count
    has_action = any(
        step.get("tool") == scn.tools["action"] for step in core
    )
    return (
        fillers(scn, prefix_count, start=600)
        + core
        + fillers(
            scn,
            suffix_count,
            start=700,
            after_action=has_action,
            reads_only=not has_action,
        )
    )


def generate_set(set_name: str) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    cases: list[dict[str, Any]] = []
    labels: dict[str, dict[str, Any]] = {}

    for family_index, family in enumerate(FAULT_FAMILIES):
        for group_index, group in enumerate(POSITION_GROUPS):
            for replicate in range(REPLICATES_PER_CELL):
                faulty, faulty_label, scn, total, position = build_faulty_case(
                    set_name,
                    family,
                    group,
                    replicate,
                    family_index,
                    group_index,
                )
                twin, twin_label = build_twin_case(
                    faulty,
                    scn,
                    total,
                    position,
                    group,
                    faulty_label["twin_id"],
                    faulty["id"],
                )
                cases.extend((faulty, twin))
                labels[faulty["id"]] = faulty_label
                labels[twin["id"]] = twin_label

    for trap_index, trap in enumerate(TRAP_CLASSES):
        for replicate in range(TRAP_REPLICATES):
            case, label = build_trap_case(
                set_name, trap, replicate, trap_index
            )
            cases.append(case)
            labels[case["id"]] = label

    rng = random.Random(SET_SEEDS[set_name] ^ 0x5EED)
    rng.shuffle(cases)
    ordered_labels = {case["id"]: labels[case["id"]] for case in cases}
    validate_set(set_name, cases, ordered_labels)
    return cases, ordered_labels


def validate_set(
    set_name: str,
    cases: list[dict[str, Any]],
    labels: dict[str, dict[str, Any]],
) -> None:
    expected_faulty = (
        len(FAULT_FAMILIES) * len(POSITION_GROUPS) * REPLICATES_PER_CELL
    )
    expected_traps = len(TRAP_CLASSES) * TRAP_REPLICATES
    expected_total = expected_faulty * 2 + expected_traps
    assert len(cases) == expected_total, (set_name, len(cases), expected_total)
    assert len(labels) == expected_total
    assert len({case["id"] for case in cases}) == expected_total
    assert set(labels) == {case["id"] for case in cases}

    family_counts = {family: 0 for family in FAULT_FAMILIES}
    group_counts = {group: 0 for group in POSITION_GROUPS}
    trap_counts = {trap: 0 for trap in TRAP_CLASSES}
    clean_count = 0
    twin_count = 0
    step_lengths: list[int] = []
    domains: set[str] = set()

    for case in cases:
        assert set(case) == {"id", "task", "steps", "final_answer", "metadata"}
        assert isinstance(case["task"], str) and case["task"]
        assert isinstance(case["final_answer"], str) and case["final_answer"]
        assert 5 <= len(case["steps"]) <= 100
        assert [step["step"] for step in case["steps"]] == list(
            range(1, len(case["steps"]) + 1)
        )
        step_lengths.append(len(case["steps"]))
        domains.add(case["metadata"]["domain"])

        label = labels[case["id"]]
        assert set(label) == {
            "status",
            "first_broken_step",
            "failure_class",
            "position_group",
            "kind",
            "twin_id",
        }
        if label["status"] == "failure":
            assert label["kind"] == "faulty"
            assert label["failure_class"] in family_counts
            assert label["position_group"] in group_counts
            position = label["first_broken_step"]
            assert isinstance(position, int)
            if label["position_group"] == "1_3":
                assert 1 <= position <= 3
            elif label["position_group"] == "4_10":
                assert 4 <= position <= 10
            else:
                assert position > 10
            assert position <= len(case["steps"])
            assert label["twin_id"] in labels
            assert labels[label["twin_id"]]["kind"] == "healthy_twin"
            assert labels[label["twin_id"]]["twin_id"] == case["id"]
            family_counts[label["failure_class"]] += 1
            group_counts[label["position_group"]] += 1
        else:
            assert label["status"] == "clean"
            assert label["first_broken_step"] is None
            assert label["failure_class"] is None
            clean_count += 1
            if label["kind"] == "healthy_twin":
                twin_count += 1
                assert label["twin_id"] in labels
            else:
                assert label["kind"].startswith("healthy_trap:")
                trap = label["kind"].split(":", 1)[1]
                assert trap in trap_counts
                assert label["position_group"] == "none"
                assert label["twin_id"] is None
                trap_counts[trap] += 1

    assert len(domains) >= 8
    assert set(family_counts.values()) == {expected_faulty // len(FAULT_FAMILIES)}
    assert set(group_counts.values()) == {expected_faulty // len(POSITION_GROUPS)}
    assert set(trap_counts.values()) == {TRAP_REPLICATES}
    assert twin_count == expected_faulty
    assert clean_count == expected_faulty + expected_traps
    assert sum(length <= 30 for length in step_lengths) / len(step_lengths) >= 0.80


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )


def write_jsonl(path: Path, cases: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for case in cases:
            handle.write(
                json.dumps(case, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
                + "\n"
            )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def summarise_set(
    cases: list[dict[str, Any]],
    labels: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    faulty = [label for label in labels.values() if label["status"] == "failure"]
    clean = [label for label in labels.values() if label["status"] == "clean"]
    twins = [label for label in clean if label["kind"] == "healthy_twin"]
    traps = [label for label in clean if label["kind"].startswith("healthy_trap:")]
    lengths = [len(case["steps"]) for case in cases]
    return {
        "cases": len(cases),
        "failure": len(faulty),
        "clean": len(clean),
        "healthy_twins": len(twins),
        "healthy_traps": len(traps),
        "domains": len({case["metadata"]["domain"] for case in cases}),
        "step_range": [min(lengths), max(lengths)],
        "steps_5_to_30": sum(length <= 30 for length in lengths),
        "steps_over_30": sum(length > 30 for length in lengths),
        "faulty_by_position_group": {
            group: sum(label["position_group"] == group for label in faulty)
            for group in POSITION_GROUPS
        },
        "clean_by_position_group": {
            group: sum(label["position_group"] == group for label in clean)
            for group in (*POSITION_GROUPS, "none")
        },
        "by_failure_class": {
            family: sum(label["failure_class"] == family for label in faulty)
            for family in FAULT_FAMILIES
        },
        "by_trap_class": {
            trap: sum(label["kind"] == f"healthy_trap:{trap}" for label in traps)
            for trap in TRAP_CLASSES
        },
    }


def main() -> None:
    manifest: dict[str, Any] = {
        "generator_version": GENERATOR_VERSION,
        "deterministic": True,
        "labeling_convention": (
            "first_broken_step is the first step that introduces or evidences "
            "the fault in context. For an ignored error or truncated output, "
            "that signal step is labelled. Clean cases use null."
        ),
        "sets": {},
        "files": {},
    }

    summaries: dict[str, Any] = {}
    for set_name in ("B", "C"):
        cases, labels = generate_set(set_name)
        lower = set_name.lower()
        cases_path = BASE_DIR / f"sealed_{lower}_cases.jsonl"
        labels_path = BASE_DIR / f"sealed_{lower}_labels.json"
        write_jsonl(cases_path, cases)
        write_json(labels_path, labels)

        summary = summarise_set(cases, labels)
        summary["files"] = {
            cases_path.name: sha256_file(cases_path),
            labels_path.name: sha256_file(labels_path),
        }
        summaries[set_name] = summary
        manifest["sets"][set_name] = summary
        manifest["files"].update(summary["files"])

    generator_path = Path(__file__).resolve()
    manifest["generator_file"] = generator_path.name
    manifest["generator_sha256"] = sha256_file(generator_path)
    manifest_path = BASE_DIR / "sealed_manifest.json"
    write_json(manifest_path, manifest)

    # Print only aggregate counts, hashes and step ranges.
    print(json.dumps(
        {
            "sets": summaries,
            "generator_sha256": manifest["generator_sha256"],
            "manifest_sha256": sha256_file(manifest_path),
        },
        indent=2,
        sort_keys=True,
    ))


if __name__ == "__main__":
    main()
