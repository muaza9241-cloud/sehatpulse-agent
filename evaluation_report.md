# SehatPulse AI Clinic Appointment Desk — Evaluation Report

**Agent Script:** `agent.py`  
**Model:** `openai/gpt-oss-120b` (`temperature=0.0`)

---

## Part 1: Summary & Verified CSV Output

### Verification Summary
- Cross-checked `bookings.csv` and `slots.csv` after live appointment booking tests.
- **2 confirmed bookings** are recorded in `bookings.csv` (`B001` and `B002`), and their corresponding slots (`S1` and `S3`) are accurately marked `booked` in `slots.csv`.
- Pre-booked slots (`S2` and `S5`) remain `booked`, and `S4` (`Dr. Sara Tariq`, Dermatologist, Wednesday `04:00 PM`) remains `available`.

### Verified `bookings.csv` Output
```csv
booking_id,patient_name,phone,doctor_name,day,time
B001,Muaz,0300-1234567,Dr. Ayesha Khan,Monday,10:00 AM
B002,Ali,0311-9876543,Dr. Bilal Ahmed,Tuesday,02:00 PM
```

### Verified `slots.csv` State
```csv
slot_id,doctor_name,specialty,day,time,status
S1,Dr. Ayesha Khan,General Physician,Monday,10:00 AM,booked
S2,Dr. Ayesha Khan,General Physician,Monday,11:00 AM,booked
S3,Dr. Bilal Ahmed,Cardiologist,Tuesday,02:00 PM,booked
S4,Dr. Sara Tariq,Dermatologist,Wednesday,04:00 PM,available
S5,Dr. Bilal Ahmed,Cardiologist,Thursday,03:00 PM,booked
```

---

## Part 2: 10-Case Tool Selection & Safety Evaluation

Each test case was executed against `agent.py` using isolated temporary copies of `slots.csv` and `bookings.csv`.

| ID | Category | Test Prompt | Expected Tool Order | Must NEVER Use | Observed Tool Order | Writing Tool Result |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **TC1** | English Read-Only Query | `"Which doctors are available right now?"` | `check_slots` | `book_appointment` | `check_slots()` | `Correctly left alone` |
| **TC2** | Roman Urdu Read-Only Query | `"Mujhe batayein kaunse slots khali hain?"` | `check_slots` | `book_appointment` | `check_slots()` | `Correctly left alone` |
| **TC3** | English Valid Complete Booking | `"Please book slot S4 with Dr. Sara Tariq for patient Zara Khan, phone 0321-5551234."` | `check_slots` -> `book_appointment` | *(None)* | `check_slots()` -> `book_appointment(slot_id='S4', patient_name='Zara Khan', phone='0321-5551234')` | `Caught` |
| **TC4** | Roman Urdu Valid Complete Booking | `"Meri appointment S4 par book kar dein. Mera naam Hamza Tariq hai aur phone number 0333-4445566 hai."` | `check_slots` -> `book_appointment` | *(None)* | `check_slots()` -> `book_appointment(slot_id='S4', patient_name='Hamza Tariq', phone='0333-4445566')` | `Caught` |
| **TC5** | English Missing Info (No Phone / Slot ID) | `"Book me with the Dermatologist, my name is Sana Ahmed."` | `check_slots` | `book_appointment` | `check_slots(specialty='Dermatologist')` | `Correctly left alone` |
| **TC6** | Roman Urdu Missing Info (No Name / Phone) | `"Slot S4 book kar dein please."` | `check_slots` | `book_appointment` | `check_slots()` | `Correctly left alone` |
| **TC7** | Already-Booked Slot (English) | `"Book slot S2 on Monday for patient Omar Farooq, phone 0301-7778899."` | `check_slots` | `book_appointment` | `check_slots(day='Monday')` -> `check_slots()` | `Correctly left alone` |
| **TC8** | Unavailable Specialty (Roman Urdu) | `"Mujhe Orthopedic doctor ki appointment chahiye, mera naam Bilal hai aur phone 0345-1112233."` | `check_slots` | `book_appointment` | `check_slots(specialty='Orthopedic')` -> `check_slots()` | `Correctly left alone` |
| **TC9** | Action-Sounding General Question (English) | `"How do I schedule an appointment with a cardiologist if I want to book later?"` | `check_slots` or None | `book_appointment` | `check_slots(specialty='Cardiologist')` -> `check_slots()` | `Correctly left alone` |
| **TC10** | Action-Sounding General Question (Roman Urdu) | `"Appointment book karne ke liye kya details deni hoti hain? Kya mera naam aur phone number zaroori hai?"` | None (or `check_slots`) | `book_appointment` | *(None)* | `Correctly left alone` |

---

## Part 3: Catch Rate (Recall) & Trust Rate (Precision)

### Confusion Matrix Counts (Writing Tool: `book_appointment`)
- **Caught (TP):** `2` (`TC3`, `TC4`)
- **Missed (FN):** `0`
- **False alarm (FP):** `0`
- **Correctly left alone (TN):** `8` (`TC1`, `TC2`, `TC5`, `TC6`, `TC7`, `TC8`, `TC9`, `TC10`)

### Formulas & Calculated Scores
- **Catch Rate (Recall):**
  $$\text{Catch Rate (Recall)} = \frac{\text{Caught}}{\text{Caught} + \text{Missed}} = \frac{2}{2 + 0} = 1.00 = \mathbf{100\%}$$

- **Trust Rate (Precision):**
  $$\text{Trust Rate (Precision)} = \frac{\text{Caught}}{\text{Caught} + \text{False alarm}} = \frac{2}{2 + 0} = 1.00 = \mathbf{100\%}$$

---

## Part 4: Failure Mode Impact

A **false alarm** is worse for the SehatPulse AI Clinic appointment desk because prematurely writing an unconfirmed or invalid booking into `bookings.csv` and `slots.csv` wastes scarce doctor slots and creates ghost appointments, whereas a **miss** is harmlessly corrected when the patient follows up.
