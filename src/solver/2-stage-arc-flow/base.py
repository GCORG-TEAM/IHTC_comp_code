import sys
import os
from collections import defaultdict
from gurobipy import Model, GRB
import copy
from timeit import default_timer as timer

# Determine the base directory dynamically
base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
parser_dir = os.path.join(base_dir, "parser")

# Add the parser directory to the system path
sys.path.insert(0, parser_dir)

from IHTC_Parser import parser

def extract_sets(data):
    """
    Extract sets from the parsed instance object.
    :param data: Parsed instance object
    :return: Dictionary containing sets
    """
    sets = {}

    # Days
    sets["days"] = set(range(0, data.days))

    sets["shifts"] = set(range(3 * data.days))

    # Skill levels
    sets["skill_levels"] = set(range(1, data.skill_levels + 1))

    # Shift types
    sets["shift_types"] = set(data.shift_types)

    sets["genders"] = set(patient.gender for patient in data.patients)

    # Age groups
    sets["age_groups"] = sorted(list(data.age_groups))

    # Nurses
    sets["nurses"] = {nurse.id: nurse for nurse in data.nurses}

    # Rooms
    sets["rooms"] = {room.id for room in data.rooms}

    # Operating theaters
    sets["operating_theaters"] = {ot.id: ot for ot in data.operating_theaters}

    # Surgeons
    sets["surgeons"] = {surgeon.id: surgeon for surgeon in data.surgeons}

    # Patients
    sets["patients"] = {patient.id: patient for patient in data.patients}

    sets["patient_copies"] = {
        (patientday.id, patientday.day): patientday for patientday in data.patient_copies
    }

    sets["patient_copies_per_patient"] = {patient: set() for patient in sets["patients"]}

    for patient, day in sets["patient_copies"]:
        sets["patient_copies_per_patient"][patient].add((patient, day))

    sets["patient_copies_per_day"] = {day: set() for day in sets["days"]}

    for patient, day in sets["patient_copies"]:
        sets["patient_copies_per_day"][day].add((patient, day))

    # Occupants
    sets["occupants"] = {occupant.id for occupant in data.occupants}

    # Nurses with shifts
    sets["nurse_shifts"] = {
        (nurse.id, shift.day, shift.type) for nurse in data.nurses for shift in nurse.working_shifts
    }

    # Patient incompatible rooms
    sets["patient_incompatible_rooms"] = {(patient.id, room_id)
                                        for patient in data.patients
                                        for room_id in patient.incompatible_room_ids}

    # Room capacities
    sets["room_capacities"] = {room.id: room.capacity for room in data.rooms}

    # Surgeon max surgery time per day
    sets["surgeon_max_time"] = {
        (surgeon.id, day): surgeon.max_surgery_time[day] for surgeon in data.surgeons
        for day in sets["days"]
    }

    return sets

    
def to_json(model, dayset, nurseset, patient_ot_sol):
    """
    Converts the solution from the optimization model to a structured JSON format.
    """
    import json

    # Placeholder for patients and nurses
    patients_output = []
    nurses_output = []

    # Extract solution values for patients
    patients = {}
    for v in model.getVars():
        if v.varName.startswith("PatientAdmission") and v.x > 0:
            parts = v.varName.split("_")
            patient = parts[1]
            if patient[0] == "a":
                continue
            day = int(parts[2])
            room = parts[3]
            patients[patient] = {
                "admission_day": day,
                "room": room,
                "operating_theater": patient_ot_sol[patient],
                "var_value": v.x,
            }
    for patient, admission in patients.items():
        patients_output.append({
            "id": patient,
            "admission_day": admission["admission_day"],
            "room": admission["room"],
            "operating_theater": admission["operating_theater"],
            "var_value": admission["var_value"],
        })

    # Extract solution values for nurses
    nurses = {n: {d: {"shift": "", "rooms": [], "var_value": []} for d in dayset} for n in nurseset}
    for v in model.getVars():
        if v.varName.startswith("NurseToRoom") and v.x > 0:
            parts = v.varName.split("_")
            nurse = parts[1]
            room = parts[2]
            shift = parts[3]
            day = int(shift) // 3
            shift_type = ["early", "late", "night"][int(shift) % 3]

            nurses[nurse][day]["shift"] = shift_type
            nurses[nurse][day]["rooms"].append(room)
            nurses[nurse][day]["var_value"].append(v.x)

    for nurse, assignments in nurses.items():
        n = {"id": nurse, "assignments": []}
        for day, assignment in assignments.items():
            if not assignment["shift"]:
                continue
            n["assignments"].append({
                "day": day,
                "shift": assignment["shift"],
                "rooms": assignment["rooms"],
                "var_value": assignment["var_value"],
            })
        nurses_output.append(n)

    solution_output = {"patients": patients_output, "nurses": nurses_output}

    return json.dumps(solution_output, indent=4)