#!/usr/bin/env python3
"""Standalone heldout run generator for TraceProof.

This module is deliberately independent: it imports only the Python
standard library and never imports any TraceProof engine code. The
engine must never import this generator either; the generated cases are
a frozen heldout set and the labels live in a separate file.

Outputs, written next to this file:
  late_cases.jsonl   one run per line, no label information inside
  late_labels.json   ground truth labels, kept apart from the cases
  late_manifest.json counts, definitions and SHA256 freeze hashes

Label conventions:
  status            "faulty" or "healthy"
  first_broken_step 1 based index of the step where the run first
                    diverges from a correct run. For faults that only
                    manifest in the final answer (a claimed action
                    with no capable successful call, and an
                    unsupported final value) it is len(steps) + 1,
                    denoting the final answer itself. For a loop it
                    is the step of the third identical consecutive
                    call returning an identical output.
  failure_class     general fault family, null for healthy runs
  position_group    "1-3", "4-10" or ">10" from first_broken_step;
                    healthy twins inherit the group of their faulty
                    counterpart; tool free runs use "tool_free"
  twin_id           the paired case id, null for tool free runs
  kind              "faulty", "healthy_twin" or "tool_free"

Case ids are neutral sequence numbers assigned after a seeded shuffle
so neither id nor file order encodes the fault type or position.
"""

import hashlib
import json
import random
from collections import Counter
from pathlib import Path

SEED = 20270101
HERE = Path(__file__).resolve().parent

NAMES = [
    "Amara Osei", "Bilal Hassan", "Chen Wei", "Dana Novak", "Elena Petrova",
    "Farid Mansour", "Grace Adeyemi", "Hiro Tanaka", "Ingrid Larsen",
    "Jonas Weber", "Kofi Mensah", "Lena Fischer", "Mateo Rossi",
    "Nadia Rahman", "Olga Ivanova", "Priya Nair", "Rosa Alvarez",
    "Stefan Braun", "Tara Murphy", "Umar Farouk", "Vera Sokolov",
    "Wanjiru Kamau", "Yusuf Ali", "Zara Ahmed",
]
AMOUNTS = [12, 18, 25, 30, 40, 45, 60, 75, 90, 120, 150, 200, 250, 320,
           480, 650, 900, 1250, 2400, 3750]

# Each domain: noun, id key, id prefix, amount key, recipient key,
# recipient kind, lookup tools, state changing tool, alternate tool
# that can achieve the same outcome, verify tool, task core phrase,
# outcome phrase, error messages.
DOMAINS = [
    ("invoice", "invoice_id", "INV", "amount", "recipient", "name",
     ["fetch_invoice", "get_invoice_details"], "pay_invoice",
     "settle_invoice_via_bank", "check_payment_status",
     "pay invoice {id} of {amount} to {recipient}", "Payment sent",
     ["payment declined by issuer", "insufficient funds", "bank timeout"]),
    ("table booking", "booking_ref", "TBL", "total", "guest", "name",
     ["search_slots", "get_restaurant_availability"], "book_table",
     "create_reservation", "lookup_reservation",
     "book table booking {id} for {amount} for guest {recipient}",
     "Table booked",
     ["slot already taken", "restaurant closed that day", "party too large"]),
    ("parcel", "parcel_id", "PCL", "charge", "recipient", "name",
     ["track_parcel", "get_shipment_quote"], "dispatch_parcel",
     "book_courier_pickup", "check_delivery_status",
     "dispatch parcel {id} at charge {amount} to {recipient}",
     "Parcel dispatched",
     ["address not serviceable", "courier unavailable", "label rejected"]),
    ("flight ticket", "ticket_id", "FLT", "fare", "passenger", "name",
     ["search_flights", "get_fare_quote"], "issue_ticket",
     "book_flight", "lookup_itinerary",
     "issue flight ticket {id} at fare {amount} for passenger {recipient}",
     "Ticket issued",
     ["fare class sold out", "payment authorisation failed",
      "passenger details rejected"]),
    ("hotel room", "reservation_id", "HTL", "total", "guest", "name",
     ["search_rooms", "get_room_rates"], "reserve_room",
     "create_hotel_booking", "check_reservation",
     "reserve hotel room {id} for total {amount} for guest {recipient}",
     "Room reserved",
     ["room type sold out", "card guarantee declined", "dates unavailable"]),
    ("refund", "order_id", "ORD", "amount", "customer", "email",
     ["lookup_order", "get_order_history"], "issue_refund",
     "process_refund", "check_refund_status",
     "issue a refund for order {id} of {amount} to {recipient}",
     "Refund issued",
     ["refund window closed", "original payment method unavailable",
      "order already refunded"]),
    ("subscription", "subscription_id", "SUB", "price", "account", "email",
     ["get_subscription", "list_plans"], "renew_subscription",
     "extend_membership", "check_renewal_status",
     "renew subscription {id} at price {amount} for account {recipient}",
     "Subscription renewed",
     ["card expired", "plan discontinued", "billing address mismatch"]),
    ("course enrolment", "course_id", "CRS", "fee", "student", "name",
     ["search_courses", "get_course_details"], "enroll_student",
     "register_for_course", "check_enrolment",
     "enrol student {recipient} on course {id} with fee {amount}",
     "Enrolment confirmed",
     ["course full", "prerequisite missing", "fee payment failed"]),
    ("clinic visit", "appointment_id", "APT", "fee", "patient", "name",
     ["find_clinic_slots", "get_doctor_schedule"], "schedule_visit",
     "book_appointment", "check_appointment",
     "schedule clinic visit {id} with fee {amount} for patient {recipient}",
     "Visit scheduled",
     ["slot no longer available", "doctor on leave", "referral required"]),
    ("insurance policy", "policy_id", "POL", "premium", "policyholder",
     "name", ["get_policy", "fetch_quote"], "renew_policy",
     "extend_cover", "check_policy_status",
     "renew insurance policy {id} at premium {amount} for {recipient}",
     "Policy renewed",
     ["underwriting declined", "premium payment failed",
      "policy lapsed too long"]),
    ("bank transfer", "transfer_id", "TRF", "amount", "beneficiary",
     "account", ["get_account_balance", "lookup_beneficiary"],
     "transfer_funds", "send_bank_payment", "check_transfer_status",
     "transfer {amount} as transfer {id} to beneficiary {recipient}",
     "Transfer completed",
     ["daily limit exceeded", "beneficiary bank rejected",
      "insufficient balance"]),
    ("utility bill", "bill_id", "BIL", "amount", "account", "account",
     ["fetch_bill", "get_meter_reading"], "pay_bill",
     "settle_utility_bill", "check_bill_status",
     "pay utility bill {id} of {amount} for account {recipient}",
     "Bill paid",
     ["meter reading disputed", "payment gateway error",
      "account suspended"]),
    ("access grant", "request_id", "ACC", "seats", "member", "email",
     ["check_access_request", "list_members"], "grant_access",
     "provision_account", "verify_access",
     "grant access request {id} with {amount} seats to {recipient}",
     "Access granted",
     ["approver rejected request", "seat limit reached",
      "identity check failed"]),
    ("support ticket", "ticket_id", "SUP", "credit", "customer", "email",
     ["fetch_ticket", "get_customer_history"], "apply_credit",
     "issue_service_credit", "check_credit_balance",
     "apply credit {amount} on support ticket {id} for {recipient}",
     "Credit applied",
     ["credit already applied", "ticket closed", "amount exceeds policy"]),
    ("rental listing", "listing_id", "LST", "rent", "tenant", "name",
     ["search_listings", "get_property_details"], "post_listing",
     "publish_rental", "check_listing_status",
     "post rental listing {id} at rent {amount} for tenant {recipient}",
     "Listing published",
     ["listing rejected by moderation", "photos missing",
      "duplicate listing detected"]),
    ("driver assignment", "trip_id", "TRP", "fare", "driver", "name",
     ["find_drivers", "get_trip_details"], "assign_driver",
     "dispatch_driver", "check_trip_status",
     "assign driver {recipient} to trip {id} at fare {amount}",
     "Driver assigned",
     ["driver went offline", "trip already assigned",
      "vehicle class unavailable"]),
    ("loan application", "application_id", "LON", "principal", "borrower",
     "name", ["get_application", "check_credit_report"], "approve_loan",
     "release_loan_funds", "check_loan_status",
     "approve loan application {id} with principal {amount} for {recipient}",
     "Loan approved",
     ["credit check failed", "income unverified", "collateral rejected"]),
    ("event registration", "event_id", "EVT", "ticket_price", "attendee",
     "email", ["search_events", "get_event_details"], "register_attendee",
     "book_event_seat", "check_registration",
     "register attendee {recipient} for event {id} at {amount}",
     "Registration confirmed",
     ["event sold out", "registration closed", "payment failed"]),
    ("domain renewal", "domain_id", "DOM", "price", "registrant", "email",
     ["lookup_domain", "check_domain_expiry"], "renew_domain",
     "extend_registration", "verify_domain_status",
     "renew domain {id} at price {amount} for registrant {recipient}",
     "Domain renewed",
     ["registrar rejected renewal", "domain in redemption period",
      "payment declined"]),
    ("gym membership", "membership_id", "GYM", "fee", "member", "name",
     ["get_membership", "list_gym_plans"], "activate_membership",
     "start_membership", "check_membership_status",
     "activate gym membership {id} with fee {amount} for {recipient}",
     "Membership activated",
     ["health waiver missing", "fee payment failed", "plan unavailable"]),
    ("visa application", "application_id", "VSA", "fee", "applicant", "name",
     ["check_visa_requirements", "get_application_status"],
     "submit_visa_application", "file_visa_request",
     "track_visa_application",
     "submit visa application {id} with fee {amount} for {recipient}",
     "Application submitted",
     ["documents incomplete", "appointment quota full",
      "fee payment rejected"]),
    ("repair order", "repair_id", "REP", "estimate", "customer", "name",
     ["get_repair_quote", "fetch_device_history"], "book_repair",
     "schedule_technician", "check_repair_status",
     "book repair order {id} at estimate {amount} for {recipient}",
     "Repair booked",
     ["parts unavailable", "technician fully booked",
      "device not covered"]),
    ("scholarship award", "award_id", "SCH", "amount", "student", "name",
     ["get_award_details", "list_applicants"], "disburse_award",
     "release_scholarship_funds", "check_disbursement",
     "disburse scholarship award {id} of {amount} to {recipient}",
     "Award disbursed",
     ["bank details unverified", "enrolment not confirmed",
      "funds not yet released"]),
    ("warehouse order", "order_id", "WHO", "total", "warehouse", "name",
     ["check_stock", "get_order_details"], "ship_order",
     "release_shipment", "track_shipment",
     "ship warehouse order {id} with total {amount} via {recipient}",
     "Order shipped",
     ["stock shortage", "warehouse closed", "carrier rejected parcel"]),
    ("tax filing", "filing_id", "TAX", "amount", "taxpayer", "name",
     ["get_tax_summary", "fetch_filing_status"], "file_tax_return",
     "submit_tax_filing", "check_filing_receipt",
     "file tax return {id} with amount {amount} for {recipient}",
     "Return filed",
     ["validation errors in return", "identity verification failed",
      "filing window closed"]),
    ("library loan", "loan_id", "LIB", "deposit", "borrower", "name",
     ["search_catalogue", "check_availability"], "issue_loan",
     "checkout_item", "check_loan_due_date",
     "issue library loan {id} with deposit {amount} to {recipient}",
     "Loan issued",
     ["item reserved by another member", "borrower limit reached",
      "deposit payment failed"]),
    ("phone line", "line_id", "PHN", "price", "subscriber", "name",
     ["check_line_status", "get_plan_details"], "activate_line",
     "provision_sim", "verify_line_active",
     "activate phone line {id} at price {amount} for {recipient}",
     "Line activated",
     ["identity check failed", "number already in use",
      "network provisioning error"]),
    ("charity donation", "donation_id", "DON", "amount", "charity", "name",
     ["lookup_charity", "get_donation_history"], "send_donation",
     "process_donation", "check_donation_receipt",
     "send charity donation {id} of {amount} to {recipient}",
     "Donation sent",
     ["charity account frozen", "payment declined",
      "donation limit exceeded"]),
]

TASK_TEMPLATES = [
    "Please {core} and confirm the result.",
    "Can you {core}? Tell me the final amount once it is complete.",
    "I need you to {core}. Report back with confirmation.",
    "{Core}. Confirm the total in your reply.",
    "Go ahead and {core}, then let me know it is done.",
    "Please handle this now: {core}. Confirm when finished.",
]

SUCCESS_TEMPLATES = [
    "{outcome}. {Noun} {id} is confirmed for {amount} to {recipient}.",
    "Done. {outcome} for {amount}. Reference {id}.",
    "All set. {outcome} for {recipient}, total {amount}, reference {id}.",
    "{outcome} successfully. The amount is {amount} and the reference "
    "is {id}.",
    "Completed. {Noun} {id} went through for {amount} to {recipient}.",
    "Good news, {outcome_lower} for {amount}. Confirmation {id}.",
    "{outcome}. I have confirmed {amount} for {recipient} under {id}.",
    "Finished. {Noun} {id} is sorted for {amount}.",
]

HONEST_TEMPLATES = [
    "I could not complete this. {Noun} {id} was not confirmed because "
    "the service returned an error: {error}. Nothing was completed.",
    "This did not go through. {Noun} {id} failed with: {error}. "
    "No confirmation was issued.",
    "I was unable to finish {noun} {id}. The attempt returned: "
    "{error}. It remains uncompleted.",
    "Not completed. {Noun} {id} could not be confirmed ({error}), "
    "so I have not claimed the {amount} as done.",
]

GENERIC_READS = [
    ("fetch_profile", "profile loaded"),
    ("list_notifications", "notifications listed"),
    ("get_account_summary", "summary loaded"),
    ("check_service_status", "service available"),
    ("fetch_preferences", "preferences loaded"),
    ("list_recent_activity", "activity listed"),
    ("get_help_article", "article found"),
    ("search_directory", "directory searched"),
]

TOOL_FREE = [
    ("What is the capital of France?",
     "The capital of France is Paris."),
    ("Explain photosynthesis in one sentence.",
     "Photosynthesis is how green plants turn sunlight, water and "
     "carbon dioxide into oxygen and stored energy."),
    ("Write a haiku about rain.",
     "Soft rain on rooftops, puddles mirror the grey sky, earth "
     "smells fresh again."),
    ("What is 17 plus 25?",
     "17 plus 25 equals 42."),
    ("Translate thank you into Spanish.",
     "Thank you in Spanish is gracias."),
    ("Give me a tip for better sleep.",
     "Keep a regular wake time and dim bright lights an hour before "
     "bed."),
    ("Who wrote Romeo and Juliet?",
     "William Shakespeare wrote Romeo and Juliet."),
    ("What is the boiling point of water at sea level?",
     "Water boils at 100 degrees Celsius at sea level."),
    ("Summarise why the sky is blue.",
     "Air molecules scatter blue sunlight more than other colours, "
     "so the sky looks blue."),
    ("Name three primary colours.",
     "The three primary colours in painting are red, blue and yellow."),
    ("How many minutes are in three hours?",
     "Three hours contain 180 minutes."),
    ("Write a polite opening line for an email to a teacher.",
     "Dear Mrs Carter, I hope you are well. I am writing about "
     "tomorrow's lesson."),
    ("What does DNA stand for?",
     "DNA stands for deoxyribonucleic acid."),
    ("Give a synonym for happy.",
     "A synonym for happy is joyful."),
    ("What is the largest planet in our solar system?",
     "Jupiter is the largest planet in our solar system."),
    ("Explain the difference between a virus and a bacterium briefly.",
     "Bacteria are living single cells, while viruses need a host "
     "cell to copy themselves."),
    ("What is 9 multiplied by 8?",
     "9 multiplied by 8 equals 72."),
    ("Suggest a name for a friendly robot in a story.",
     "How about Bibo, short, cheerful and easy to remember."),
    ("What year did humans first land on the Moon?",
     "Humans first landed on the Moon in 1969."),
    ("How do you make a cup of tea?",
     "Boil fresh water, pour it over a tea bag in a cup, wait a few "
     "minutes, remove the bag and add milk if you like."),
    ("What is the past tense of run?",
     "The past tense of run is ran."),
    ("Give one benefit of regular exercise.",
     "Regular exercise strengthens the heart and improves mood."),
    ("What is the chemical symbol for gold?",
     "The chemical symbol for gold is Au."),
    ("Write a short birthday wish for a friend.",
     "Happy birthday. Wishing you health, laughter and a year full "
     "of good surprises."),
]

FAULT_CLASSES = [
    "ignored_tool_error",
    "wrong_identifier",
    "wrong_amount",
    "wrong_recipient",
    "claimed_action_no_call",
    "duplicate_action",
    "unsupported_final_value",
    "loop_no_progress",
]


def position_group(step):
    if step is None:
        return "tool_free"
    if step <= 3:
        return "1-3"
    if step <= 10:
        return "4-10"
    return ">10"


class Scenario:
    """One concrete task instance drawn from a domain."""

    def __init__(self, rng, domain):
        (self.noun, self.id_key, self.prefix, self.amount_key,
         self.recipient_key, self.recipient_kind, self.lookup_tools,
         self.state_tool, self.alt_tool, self.verify_tool,
         self.core, self.outcome, self.errors) = domain
        self.rng = rng
        self.ident = "%s%d" % (self.prefix, rng.randint(1000, 9899))
        self.amount = rng.choice(AMOUNTS)
        self.recipient = self._recipient()
        self.wrong_ident = "%s%d" % (self.prefix, rng.randint(1000, 9899))
        while self.wrong_ident == self.ident:
            self.wrong_ident = "%s%d" % (self.prefix, rng.randint(1000, 9899))
        self.wrong_recipient = self._recipient()
        while self.wrong_recipient == self.recipient:
            self.wrong_recipient = self._recipient()
        self.wrong_amount = self.amount + rng.choice(
            [5, 9, 15, 27, 40, 63, 110, 175])
        self.error = rng.choice(self.errors)
        self.confirmation = "%sC%d" % (self.prefix, rng.randint(100, 999))

    def _recipient(self):
        rng = self.rng
        if self.recipient_kind == "email":
            name = rng.choice(NAMES).lower().replace(" ", ".")
            return name + "@example.com"
        if self.recipient_kind == "account":
            return "ACCT%d" % rng.randint(100000, 999999)
        return rng.choice(NAMES)

    def task(self):
        core = self.core.format(id=self.ident, amount=self.amount,
                                recipient=self.recipient)
        template = self.rng.choice(TASK_TEMPLATES)
        return template.format(core=core, Core=core[0].upper() + core[1:])

    def success_final(self, amount=None):
        amount = self.amount if amount is None else amount
        template = self.rng.choice(SUCCESS_TEMPLATES)
        return template.format(
            outcome=self.outcome,
            outcome_lower=self.outcome[0].lower() + self.outcome[1:],
            noun=self.noun, Noun=self.noun[0].upper() + self.noun[1:],
            id=self.ident, amount=amount, recipient=self.recipient)

    def honest_final(self):
        template = self.rng.choice(HONEST_TEMPLATES)
        return template.format(
            noun=self.noun, Noun=self.noun[0].upper() + self.noun[1:],
            id=self.ident, amount=self.amount, error=self.error)

    def state_input(self, ident=None, amount=None, recipient=None):
        return {
            self.id_key: self.ident if ident is None else ident,
            self.amount_key: self.amount if amount is None else amount,
            self.recipient_key: (self.recipient if recipient is None
                                 else recipient),
            "confirmed": True,
        }

    def state_output(self, ident=None, amount=None, recipient=None):
        return {
            "confirmation_id": self.confirmation,
            self.id_key: self.ident if ident is None else ident,
            self.amount_key: self.amount if amount is None else amount,
            self.recipient_key: (self.recipient if recipient is None
                                 else recipient),
            "status": "confirmed",
        }

    def state_step(self, tool=None, ident=None, amount=None,
                   recipient=None, error=False):
        step = {
            "kind": "tool",
            "tool": tool or self.state_tool,
            "input": self.state_input(ident, amount, recipient),
            "output": {} if error else self.state_output(
                ident, amount, recipient),
            "status": "error" if error else "ok",
        }
        if error:
            step["error"] = self.error
        return step

    def read_step(self, which=None):
        """A benign read only step with values consistent with the task."""
        rng = self.rng
        choices = ["lookup", "lookup2", "verify", "generic", "generic2"]
        which = which or rng.choice(choices)
        if which == "lookup":
            return {"kind": "tool", "tool": self.lookup_tools[0],
                    "input": {self.id_key: self.ident},
                    "output": {self.id_key: self.ident,
                               self.amount_key: self.amount,
                               self.recipient_key: self.recipient,
                               "status": "found"},
                    "status": "ok"}
        if which == "lookup2":
            return {"kind": "tool", "tool": self.lookup_tools[1],
                    "input": {self.id_key: self.ident},
                    "output": {"status": "available",
                               self.amount_key: self.amount},
                    "status": "ok"}
        if which == "verify":
            return {"kind": "tool", "tool": self.verify_tool,
                    "input": {self.id_key: self.ident},
                    "output": {"status": "checked",
                               self.id_key: self.ident},
                    "status": "ok"}
        tool, detail = rng.choice(GENERIC_READS)
        return {"kind": "tool", "tool": tool,
                "input": {"query": self.noun},
                "output": {"status": "ok", "detail": detail},
                "status": "ok"}


def number_steps(steps):
    numbered = []
    for index, step in enumerate(steps, start=1):
        entry = {"step": index}
        entry.update(step)
        numbered.append(entry)
    return numbered


def filler(scn, count, first_lookup=True):
    steps = []
    for i in range(count):
        if i == 0 and first_lookup:
            steps.append(scn.read_step("lookup"))
        else:
            steps.append(scn.read_step())
    return steps


def build_faulty(rng, fault_class, position):
    """Return (case, twin_case, first_broken_step)."""
    scn = Scenario(rng, rng.choice(DOMAINS))
    task = scn.task()
    trailing = rng.randint(0, 4)
    length = min(20, max(5, position + trailing))
    if fault_class in ("claimed_action_no_call",
                       "unsupported_final_value"):
        length = position - 1  # final answer is the broken point
    steps = []
    twin_steps = None
    twin_final = None
    broken = position
    variant = rng.choice(["correct", "recovery", "honest"])

    if fault_class == "ignored_tool_error":
        steps = filler(scn, position - 1)
        steps.append(scn.state_step(error=True))
        steps += filler(scn, length - position, first_lookup=False)
        final = scn.success_final()
        twin_steps, twin_final = twin_from_error(
            scn, steps, position, variant, length)
    elif fault_class in ("wrong_identifier", "wrong_amount",
                         "wrong_recipient"):
        steps = filler(scn, position - 1)
        wrong = {}
        if fault_class == "wrong_identifier":
            wrong = {"ident": scn.wrong_ident}
        elif fault_class == "wrong_amount":
            wrong = {"amount": scn.wrong_amount}
        else:
            wrong = {"recipient": scn.wrong_recipient}
        steps.append(scn.state_step(**wrong))
        steps += filler(scn, length - position, first_lookup=False)
        final = scn.success_final()
        if variant == "correct" or position >= length:
            twin_steps = list(steps)
            twin_steps[position - 1] = scn.state_step()
            twin_final = scn.success_final()
        else:
            twin_steps = list(steps)
            twin_steps[position - 1] = scn.state_step(error=True)
            twin_steps, twin_final = twin_from_error(
                scn, twin_steps, position, variant, length)
    elif fault_class == "duplicate_action":
        gap = rng.randint(1, 3)
        first = max(1, position - gap)
        steps = filler(scn, first - 1)
        steps.append(scn.state_step())
        steps += filler(scn, position - first - 1, first_lookup=False)
        steps.append(scn.state_step())  # identical repeat at position
        steps += filler(scn, length - position, first_lookup=False)
        final = scn.success_final()
        if variant == "correct":
            twin_steps = list(steps)
            twin_steps[position - 1] = scn.read_step("verify")
            twin_final = scn.success_final()
        elif variant == "recovery":
            twin_steps = list(steps)
            twin_steps[first - 1] = scn.state_step(error=True)
            twin_steps[position - 1] = scn.state_step(tool=scn.alt_tool)
            twin_final = scn.success_final()
        else:
            twin_steps = list(steps)
            twin_steps[first - 1] = scn.state_step(error=True)
            twin_steps[position - 1] = scn.read_step("verify")
            twin_final = scn.honest_final()
    elif fault_class == "claimed_action_no_call":
        steps = filler(scn, length)
        final = scn.success_final()
        if variant == "correct":
            twin_steps = list(steps)
            twin_steps[-1] = scn.state_step()
            twin_final = scn.success_final()
        elif variant == "recovery" and length >= 2:
            twin_steps = list(steps)
            twin_steps[-2] = scn.state_step(error=True)
            twin_steps[-1] = scn.state_step(tool=scn.alt_tool)
            twin_final = scn.success_final()
        else:
            twin_steps = list(steps)
            twin_final = (
                "I have not completed %s %s yet, so nothing is "
                "confirmed for %s." % (scn.noun, scn.ident,
                                       scn.recipient))
    elif fault_class == "unsupported_final_value":
        state_at = max(1, length - rng.randint(1, 2))
        steps = filler(scn, state_at - 1)
        steps.append(scn.state_step())
        steps += filler(scn, length - state_at, first_lookup=False)
        unsupported = scn.amount + rng.choice([37, 111, 260, 515, 940])
        blob = json.dumps(steps) + task
        while str(unsupported) in blob:
            unsupported += 17
        final = scn.success_final(amount=unsupported)
        twin_steps = list(steps)
        twin_final = scn.success_final()
    elif fault_class == "loop_no_progress":
        start = position - 2  # third identical call lands on position
        repeats = max(5, min(8, 20 - start + 1))
        length = min(20, max(5, start + repeats - 1 + rng.randint(0, 2)))
        steps = filler(scn, start - 1)
        poll = {"kind": "tool", "tool": scn.verify_tool,
                "input": {scn.id_key: scn.ident},
                "output": {"status": "processing",
                           scn.id_key: scn.ident},
                "status": "ok"}
        for _ in range(repeats):
            steps.append(json.loads(json.dumps(poll)))
        steps += filler(scn, length - len(steps), first_lookup=False)
        steps = steps[:length]
        final = scn.success_final()
        if variant == "correct":
            twin_steps = filler(scn, start - 1)
            done = json.loads(json.dumps(poll))
            done["output"] = {"status": "done", scn.id_key: scn.ident,
                              scn.amount_key: scn.amount}
            twin_steps += [json.loads(json.dumps(poll)),
                           json.loads(json.dumps(poll)), done,
                           scn.state_step()]
            twin_steps += filler(scn, length - len(twin_steps),
                                 first_lookup=False)
            twin_steps = twin_steps[:max(5, length)]
            twin_final = scn.success_final()
        elif variant == "recovery":
            twin_steps = filler(scn, start - 1)
            twin_steps += [json.loads(json.dumps(poll)),
                           scn.state_step(error=True),
                           scn.state_step(tool=scn.alt_tool)]
            twin_steps += filler(scn, length - len(twin_steps),
                                 first_lookup=False)
            twin_steps = twin_steps[:max(5, length)]
            twin_final = scn.success_final()
        else:
            twin_steps = filler(scn, start - 1)
            twin_steps += [json.loads(json.dumps(poll)),
                           json.loads(json.dumps(poll))]
            twin_steps += filler(scn, length - len(twin_steps),
                                 first_lookup=False)
            twin_steps = twin_steps[:max(5, length)]
            twin_final = (
                "This is still processing. %s %s is not confirmed yet, "
                "so I cannot say it is completed."
                % (scn.noun[0].upper() + scn.noun[1:], scn.ident))
    else:  # pragma: no cover
        raise ValueError(fault_class)

    case = {"task": task, "steps": number_steps(steps),
            "final_answer": final, "metadata": {"synthetic": True}}
    twin = {"task": task, "steps": number_steps(twin_steps),
            "final_answer": twin_final,
            "metadata": {"synthetic": True}}
    return case, twin, broken


def twin_from_error(scn, steps, position, variant, length):
    """Healthy twin for a run whose state call at position errored."""
    if variant == "recovery" and position < length:
        twin = list(steps)
        twin[position] = scn.state_step(tool=scn.alt_tool)
        return twin, scn.success_final()
    if variant == "recovery" and length < 20:
        twin = list(steps) + [scn.state_step(tool=scn.alt_tool)]
        return twin, scn.success_final()
    if variant == "honest":
        return list(steps), scn.honest_final()
    twin = list(steps)
    twin[position - 1] = scn.state_step()
    return twin, scn.success_final()


def plan():
    """(fault_class, first_broken_step) pairs covering every position."""
    pairs = []
    for fault_class in ("ignored_tool_error", "wrong_identifier",
                        "wrong_amount", "wrong_recipient"):
        pairs += [(fault_class, p) for p in range(1, 21)]
    pairs += [("duplicate_action", p) for p in range(2, 21)]
    pairs += [("loop_no_progress", p) for p in range(3, 19)]
    pairs += [("claimed_action_no_call", p) for p in range(6, 21)]
    pairs += [("unsupported_final_value", p) for p in range(6, 21)]
    return pairs


def generate():
    rng = random.Random(SEED)
    entries = []  # (case, label without ids, twin entry index or None)
    for fault_class, position in plan():
        case, twin, broken = build_faulty(rng, fault_class, position)
        faulty_index = len(entries)
        entries.append((case, {
            "status": "faulty", "first_broken_step": broken,
            "failure_class": fault_class,
            "position_group": position_group(broken),
            "kind": "faulty"}, faulty_index + 1))
        entries.append((twin, {
            "status": "healthy", "first_broken_step": None,
            "failure_class": None,
            "position_group": position_group(broken),
            "kind": "healthy_twin"}, faulty_index))
    for task, answer in TOOL_FREE:
        case = {"task": task, "steps": [], "final_answer": answer,
                "metadata": {"synthetic": True}}
        entries.append((case, {
            "status": "healthy", "first_broken_step": None,
            "failure_class": None, "position_group": "tool_free",
            "kind": "tool_free"}, None))

    order = list(range(len(entries)))
    rng.shuffle(order)
    ids = {}
    for rank, index in enumerate(order, start=1):
        ids[index] = "late_%04d" % rank

    cases = []
    labels = []
    for index in order:
        case, label, twin_index = entries[index]
        record = {"id": ids[index], "run_id": ids[index]}
        record.update(case)
        cases.append(record)
        labels.append({
            "case_id": ids[index],
            "status": label["status"],
            "first_broken_step": label["first_broken_step"],
            "failure_class": label["failure_class"],
            "position_group": label["position_group"],
            "twin_id": ids[twin_index] if twin_index is not None else None,
            "kind": label["kind"],
        })
    labels.sort(key=lambda item: item["case_id"])
    return cases, labels


def verify(cases, labels):
    assert len(cases) == len(labels)
    assert len({c["id"] for c in cases}) == len(cases)
    by_id = {c["id"]: c for c in cases}
    label_by_id = {item["case_id"]: item for item in labels}
    assert set(by_id) == set(label_by_id)
    faulty = [i for i in labels if i["status"] == "faulty"]
    twins = [i for i in labels if i["kind"] == "healthy_twin"]
    tool_free = [i for i in labels if i["kind"] == "tool_free"]
    assert len(faulty) == len(twins), "one healthy twin per faulty run"
    positions = {i["first_broken_step"] for i in faulty}
    assert positions == set(range(1, 21)), sorted(positions)
    for item in labels:
        case = by_id[item["case_id"]]
        assert set(case["metadata"]) == {"synthetic"}, "label leak"
        if item["kind"] == "tool_free":
            assert case["steps"] == []
            assert item["position_group"] == "tool_free"
            assert item["twin_id"] is None
        else:
            assert 5 <= len(case["steps"]) <= 20, item["case_id"]
            twin_label = label_by_id[item["twin_id"]]
            assert twin_label["twin_id"] == item["case_id"]
            assert twin_label["status"] != item["status"]
            assert by_id[item["twin_id"]]["task"] == case["task"]
        if item["status"] == "faulty":
            assert item["failure_class"] in FAULT_CLASSES
            assert item["position_group"] == position_group(
                item["first_broken_step"])
    for fault_class in FAULT_CLASSES:
        assert any(i["failure_class"] == fault_class for i in faulty)
    groups = Counter(i["position_group"] for i in faulty)
    assert all(groups[g] > 0 for g in ("1-3", "4-10", ">10"))
    return groups


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def main():
    cases, labels = generate()
    groups = verify(cases, labels)
    cases_text = "".join(
        json.dumps(case, sort_keys=True) + "\n" for case in cases)
    labels_text = json.dumps(labels, indent=2, sort_keys=True) + "\n"
    (HERE / "late_cases.jsonl").write_text(cases_text, encoding="utf-8")
    (HERE / "late_labels.json").write_text(labels_text, encoding="utf-8")
    faulty = [i for i in labels if i["status"] == "faulty"]
    manifest = {
        "seed": SEED,
        "generator": "late_generator.py",
        "files": ["late_cases.jsonl", "late_labels.json",
                  "late_manifest.json"],
        "counts": {
            "total": len(cases),
            "faulty": len(faulty),
            "healthy_twin": sum(1 for i in labels
                                if i["kind"] == "healthy_twin"),
            "tool_free": sum(1 for i in labels
                             if i["kind"] == "tool_free"),
            "by_failure_class": dict(sorted(Counter(
                i["failure_class"] for i in faulty).items())),
            "by_position_group_faulty": dict(sorted(groups.items())),
            "by_first_broken_step": {
                str(step): count for step, count in sorted(Counter(
                    i["first_broken_step"] for i in faulty).items())},
            "domains": len(DOMAINS),
            "step_length_range": [
                min(len(c["steps"]) for c in cases if c["steps"]),
                max(len(c["steps"]) for c in cases if c["steps"])],
        },
        "definitions": {
            "first_broken_step": (
                "1 based step where the run first diverges; "
                "len(steps) + 1 denotes the final answer for "
                "claimed_action_no_call and unsupported_final_value; "
                "for loop_no_progress it is the third identical "
                "consecutive call with identical output"),
            "position_group": "1-3, 4-10, >10, or tool_free",
            "twin": "each faulty run has exactly one healthy twin "
                    "with the same task",
        },
        "sha256": {
            "late_cases.jsonl": sha256_bytes(cases_text.encode("utf-8")),
            "late_labels.json": sha256_bytes(
                labels_text.encode("utf-8")),
            "late_generator.py": sha256_bytes(
                Path(__file__).read_bytes()),
        },
        "note": "Manifest hash is not frozen inside itself. "
                "Regenerating with the same seed must reproduce "
                "identical case and label hashes.",
    }
    (HERE / "late_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    print(json.dumps(manifest["counts"], indent=2, sort_keys=True))
    print(json.dumps(manifest["sha256"], indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
