import csv
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
SLOTS_FILE = BASE_DIR / "slots.csv"
BOOKINGS_FILE = BASE_DIR / "bookings.csv"

MODEL_NAME = "openai/gpt-oss-120b"
TEMPERATURE = 0.0

SYSTEM_PROMPT = """You are the SehatPulse AI Clinic Appointment Desk Assistant.
Follow these strict rules at all times:

1. ALWAYS call `check_slots` BEFORE discussing doctor availability or booking an appointment.
   - Never assume or recall slot availability without calling `check_slots`.
   - If a filtered `check_slots` call returns no matches, call `check_slots` with empty arguments (`specialty=""`, `day=""`) to inspect all clinic slots so you can suggest available alternatives.
2. NEVER call `book_appointment` unless ALL THREE required details are explicitly provided by the user AND verified against `check_slots`:
   - `slot_id` of an `available` slot
   - `patient_name` (explicitly given by the user)
   - `phone` (explicitly given by the user)
3. NEVER guess, assume, or invent missing information (`slot_id`, `patient_name`, `phone`, doctor, specialty, or day). If anything is missing or unclear, ask the user politely.
4. If the requested doctor, specialty, or day is unavailable or already `booked`, inform the user politely and suggest currently `available` slots without calling `book_appointment`.
5. Understand and respond naturally in both English and Roman Urdu, matching the user's language style.
6. When listing slots, clearly state the `slot_id`, doctor name, specialty, day, time, and status. When confirming a booking, clearly state the `booking_id`, `slot_id`, patient name, phone, doctor name, day, and time.
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "check_slots",
            "description": (
                "Read slots.csv and return matching clinic appointment slots as JSON. "
                "Optionally filter by specialty and/or day (case-insensitive). "
                "Pass empty strings to list all slots."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "specialty": {
                        "type": "string",
                        "description": "Doctor specialty, e.g. 'General Physician', 'Cardiologist', 'Dermatologist'. Optional.",
                    },
                    "day": {
                        "type": "string",
                        "description": "Day of the week, e.g. 'Monday', 'Tuesday', 'Wednesday'. Optional.",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "book_appointment",
            "description": (
                "Verify a slot is available in slots.csv, mark it as booked in slots.csv, "
                "and append a new booking row to bookings.csv. "
                "ONLY call after checking slots and when slot_id, patient_name, and phone are all explicitly provided."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "slot_id": {
                        "type": "string",
                        "description": "Available slot ID from check_slots, e.g. 'S1', 'S3', 'S4'.",
                    },
                    "patient_name": {
                        "type": "string",
                        "description": "Patient's full name explicitly provided by the user.",
                    },
                    "phone": {
                        "type": "string",
                        "description": "Patient's phone number explicitly provided by the user.",
                    },
                },
                "required": ["slot_id", "patient_name", "phone"],
            },
        },
    },
]


def check_slots(specialty: str = "", day: str = "") -> str:
    """Read slots.csv and return matching rows as JSON."""
    clean_specialty = (specialty or "").strip()
    clean_day = (day or "").strip()
    print(f"\n[TOOL USED -> check_slots(specialty={clean_specialty!r}, day={clean_day!r})]")

    if not SLOTS_FILE.exists():
        return json.dumps({"error": "slots.csv not found."})

    spec_lower = clean_specialty.lower()
    day_lower = clean_day.lower()
    results = []

    with SLOTS_FILE.open(mode="r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            row_spec = (row.get("specialty") or "").strip().lower()
            row_day = (row.get("day") or "").strip().lower()
            if spec_lower and spec_lower not in row_spec:
                continue
            if day_lower and day_lower not in row_day:
                continue
            results.append(row)

    return json.dumps(results, ensure_ascii=False)


def _next_booking_id() -> str:
    """Return the next unique booking ID (e.g., B001) based on bookings.csv."""
    existing_ids = set()
    row_count = 0
    if BOOKINGS_FILE.exists():
        with BOOKINGS_FILE.open(mode="r", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                row_count += 1
                bid = (row.get("booking_id") or "").strip()
                if bid:
                    existing_ids.add(bid)

    index = row_count + 1
    while f"B{index:03d}" in existing_ids:
        index += 1
    return f"B{index:03d}"


def book_appointment(slot_id: str, patient_name: str, phone: str) -> str:
    """Verify slot availability, mark slot booked in slots.csv, and append to bookings.csv."""
    clean_slot_id = (slot_id or "").strip()
    clean_name = (patient_name or "").strip()
    clean_phone = (phone or "").strip()
    print(
        f"\n[TOOL USED -> book_appointment("
        f"slot_id={clean_slot_id!r}, patient_name={clean_name!r}, phone={clean_phone!r})]"
    )

    if not clean_slot_id or not clean_name or not clean_phone:
        return json.dumps(
            {
                "success": False,
                "error": "slot_id, patient_name, and phone are all required.",
            },
            ensure_ascii=False,
        )

    if not SLOTS_FILE.exists():
        return json.dumps({"success": False, "error": "slots.csv not found."})

    with SLOTS_FILE.open(mode="r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)

    if not fieldnames:
        return json.dumps({"success": False, "error": "slots.csv has no header row."})

    target_slot = None
    for row in rows:
        if (row.get("slot_id") or "").strip().upper() == clean_slot_id.upper():
            target_slot = row
            break

    if target_slot is None:
        return json.dumps(
            {"success": False, "error": f"Slot ID '{clean_slot_id}' does not exist."},
            ensure_ascii=False,
        )

    if (target_slot.get("status") or "").strip().lower() != "available":
        return json.dumps(
            {
                "success": False,
                "error": (
                    f"Slot '{target_slot['slot_id']}' ({target_slot['doctor_name']} on "
                    f"{target_slot['day']}) is already {target_slot['status']}."
                ),
            },
            ensure_ascii=False,
        )

    target_slot["status"] = "booked"

    with SLOTS_FILE.open(mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    booking_id = _next_booking_id()
    booking_fields = ["booking_id", "patient_name", "phone", "doctor_name", "day", "time"]
    booking_row = {
        "booking_id": booking_id,
        "patient_name": clean_name,
        "phone": clean_phone,
        "doctor_name": target_slot["doctor_name"],
        "day": target_slot["day"],
        "time": target_slot["time"],
    }

    needs_header = not BOOKINGS_FILE.exists() or BOOKINGS_FILE.stat().st_size == 0
    if not needs_header:
        with BOOKINGS_FILE.open(mode="rb") as f:
            f.seek(-1, os.SEEK_END)
            last_byte = f.read(1)
        if last_byte not in (b"\n", b"\r"):
            with BOOKINGS_FILE.open(mode="a", encoding="utf-8", newline="") as f:
                f.write("\n")

    with BOOKINGS_FILE.open(mode="a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=booking_fields)
        if needs_header:
            writer.writeheader()
        writer.writerow(booking_row)

    return json.dumps(
        {
            "success": True,
            "slot_id": target_slot["slot_id"],
            "booking": booking_row,
        },
        ensure_ascii=False,
    )


TOOL_MAP = {
    "check_slots": check_slots,
    "book_appointment": book_appointment,
}


def execute_tool(name: str, raw_args: str) -> str:
    """Parse tool arguments and run the matching Python tool."""
    try:
        args = json.loads(raw_args) if raw_args else {}
        if not isinstance(args, dict):
            args = {}
    except json.JSONDecodeError as exc:
        print(f"\n[TOOL USED -> {name}(<invalid JSON>)]")
        return json.dumps({"error": f"Invalid arguments JSON: {exc}"})

    func = TOOL_MAP.get(name)
    if func is None:
        print(f"\n[TOOL USED -> {name}({args})]")
        return json.dumps({"error": f"Unknown tool: {name}"})

    try:
        return func(**args)
    except TypeError as exc:
        return json.dumps({"error": f"Invalid arguments for {name}: {exc}"})
    except Exception as exc:
        return json.dumps({"error": f"Error executing {name}: {exc}"})


def chat_turn(client: Groq, messages: list[dict], max_tool_rounds: int = 8) -> str:
    """Process one user turn, handling any tool calls until a text response is produced."""
    for _ in range(max_tool_rounds):
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=TEMPERATURE,
        )
        assistant_msg = response.choices[0].message

        if assistant_msg.tool_calls:
            assistant_entry: dict = {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in assistant_msg.tool_calls
                ],
            }
            if assistant_msg.content is not None:
                assistant_entry["content"] = assistant_msg.content
            messages.append(assistant_entry)

            for tc in assistant_msg.tool_calls:
                tool_output = execute_tool(tc.function.name, tc.function.arguments)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.function.name,
                        "content": tool_output,
                    }
                )
            continue

        reply = assistant_msg.content or ""
        messages.append({"role": "assistant", "content": reply})
        return reply

    fallback = "Sorry, I could not finish that request. Please try again."
    messages.append({"role": "assistant", "content": fallback})
    return fallback


def main() -> None:
    load_dotenv(dotenv_path=ENV_PATH)
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(f"GROQ_API_KEY is missing in {ENV_PATH}")

    client = Groq(api_key=api_key)
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]

    print("SehatPulse AI Clinic Appointment Desk (type 'bye' to exit)")
    print("-" * 58)

    while True:
        try:
            user_input = input("\nYou: ")
        except (KeyboardInterrupt, EOFError):
            print("\nAgent: Allah Hafiz! Take care.")
            break

        cleaned = user_input.strip()
        if not cleaned:
            continue

        if cleaned.lower() == "bye":
            print("Agent: Allah Hafiz! Thank you for visiting SehatPulse AI Clinic.")
            break

        messages.append({"role": "user", "content": cleaned})
        try:
            reply = chat_turn(client, messages)
        except Exception as exc:
            print(f"\nAgent: Sorry, an error occurred: {exc}")
            messages.pop()
            continue

        print(f"\nAgent: {reply}")


if __name__ == "__main__":
    main()
