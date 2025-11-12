import json
import sys
import os
import math


class Shift:
    day: int
    type: str
    id: int
    max_load: int

    def __init__(self, day, shift, max_load):
        self.day = day
        self.type = shift
        self.max_load = max_load
        types = {"early": 0, "late": 1, "night": 2}
        self.id = 3 * self.day + types[self.type]


class Nurse:
    id: str
    skill_level: int
    working_shifts: list[Shift]
    day_to_shift_ids: dict[int, int]
    shiftid_to_pos: dict[int, int]

    def build_shifts(self, shifts):
        l = []
        for shift in shifts:
            l.append(Shift(shift["day"], shift["shift"], shift["max_load"]))
        return l

    def __init__(self, nurse):
        self.id = nurse["id"]
        self.skill_level = nurse["skill_level"]
        self.working_shifts = self.build_shifts(nurse["working_shifts"])
        self.day_to_shift_ids = {shift.day: shift.id for shift in self.working_shifts}
        self.shift_by_id = {shift.id: shift for i, shift in enumerate(self.working_shifts)}


class Room:
    id: str
    capacity: int

    def __init__(self, room):
        self.id = room["id"]
        self.capacity = room["capacity"]


class Operating_theaters:
    id: str
    availability: list[int]  # length = days

    def build_availability(self, availability):
        l = []
        for day in availability:
            l.append(day)
        return l

    def __init__(self, operating_theaters):
        self.id = operating_theaters["id"]
        self.availability = self.build_availability(operating_theaters["availability"])


class Surgeon:
    id: str
    max_surgery_time: list[int]

    def build_max_surgery_time(self, max_surgery_time):
        l = []
        for day in max_surgery_time:
            l.append(day)
        return l

    def __init__(self, surgeon):
        self.id = surgeon["id"]
        self.max_surgery_time = self.build_max_surgery_time(surgeon["max_surgery_time"])


class Patient:
    id: str
    mandatory: bool
    gender: str
    age_group: str
    length_of_stay: int
    surgery_due_day: int
    surgery_release_day: int
    surgery_duration: int
    surgeon_id: str
    incompatible_room_ids: list[str]
    workload_produced: list[int]  # size = length_of_stay*len(shift_types)
    skill_level_required: list[int]  # size = length_of_stay*len(shift_types)
    optinal: bool
    room_id: str

    def build_incompatible_room_ids(self, incompatible_room_ids):
        l = []
        for room in incompatible_room_ids:
            l.append(room)
        return l

    def build_workload_produced(self, workload_produced):
        l = []
        for workload in workload_produced:
            l.append(workload)
        return l

    def build_skill_level_required(self, skill_level_required):
        l = []
        for skill in skill_level_required:
            l.append(skill)
        return l

    def __init__(self, patient):
        self.id = patient["id"]
        self.mandatory = patient["mandatory"]
        self.gender = patient["gender"]
        self.age_group = patient["age_group"]
        self.length_of_stay = patient["length_of_stay"]
        self.surgery_release_day = patient["surgery_release_day"]
        self.surgery_due_day = patient["surgery_due_day"] if self.mandatory else None
        self.surgery_duration = patient["surgery_duration"]
        self.surgeon_id = patient["surgeon_id"]
        self.incompatible_room_ids = self.build_incompatible_room_ids(
            patient["incompatible_room_ids"])
        self.workload_produced = self.build_workload_produced(patient["workload_produced"])
        self.skill_level_required = self.build_skill_level_required(patient["skill_level_required"])
        if self.mandatory:
            self.surgery_due_day = patient["surgery_due_day"]
        self.optinal = True
        self.room_id = None


class PatientCopy(Patient):
    stay_range: list[int]

    def __init__(self, patient, day, numdays):
        self.day = day
        self.id = patient.id
        self.mandatory = patient.mandatory
        self.gender = patient.gender
        self.age_group = patient.age_group
        self.surgery_duration = patient.surgery_duration
        self.surgeon_id = patient.surgeon_id
        self.incompatible_room_ids = patient.incompatible_room_ids
        self.workload_produced = [0] * (3 * day) + patient.workload_produced
        self.workload_produced += [0] * (3 * numdays - len(self.workload_produced))
        self.skill_level_required = [0] * (3 * day) + patient.skill_level_required
        self.skill_level_required += [0] * (3 * numdays - len(self.skill_level_required))
        self.stay_range = [d for d in range(day, min(day + patient.length_of_stay, numdays))]
        self.optinal = patient.optinal


class Occupants(Patient):
    """
    Those are the patients that are already in the hospital at the beginning
    of the planning horizon.
    """

    room_id: int

    def build_workload_produced(self, workload_produced):
        l = []
        for workload in workload_produced:
            l.append(workload)
        return l

    def build_skill_level_required(self, skill_level_required):
        l = []
        for skill in skill_level_required:
            l.append(skill)
        return l

    def __init__(self, occupants):
        self.id = occupants["id"]
        self.mandatory = True
        self.gender = occupants["gender"]
        self.age_group = occupants["age_group"]
        self.length_of_stay = occupants["length_of_stay"]
        self.surgery_due_day = 0
        self.surgery_release_day = 0
        self.surgery_duration = None
        self.surgeon_id = None
        self.workload_produced = self.build_workload_produced(occupants["workload_produced"])
        self.skill_level_required = self.build_skill_level_required(
            occupants["skill_level_required"])
        self.room_id = occupants["room_id"]
        self.incompatible_room_ids = []
        self.optinal = False


class instance:

    # Number of days (int)

    # Number of skill levels (int)

    # Shift types (Vector of strings)

    # Age Groups (Vector of strings)

    # Weights (Vector of ints) :
    #    "room_mixed_age",
    #    "room_nurse_skill",
    #    "continuity_of_care",
    #    "nurse_eccessive_workload",
    #    "open_operating_theater",
    #    "surgeon_transfer",
    #    "patient_delay",
    #    "unscheduled_optional"
    # W_name

    # Occupants (Vector of occupants)

    # Patients (Vector of patients)

    # operating_theaters (Vector of operating_theaters)

    # Rooms (Vector of rooms)

    # Nurses (Vector of nurses)

    def _build(self, data, cls=None):
        return [cls(item) if cls else item for item in data]

    def __init__(self, instance):
        with open(instance) as json_file:
            data = json.load(json_file)
        self.days = data["days"]
        self.skill_levels = data["skill_levels"]
        self.shift_types = self._build(data["shift_types"])
        self.age_groups = self._build(data["age_groups"])
        self.weights = data["weights"]
        self.occupants = self._build(data["occupants"], Occupants)
        self.patients = self._build(data["patients"], Patient)
        self.patients += self.occupants

        for patient in self.patients:
            if patient.surgery_due_day is None:
                patient.surgery_due_day = self.days - 1
            assert patient.surgery_due_day < self.days
            patient.age_group = self.age_groups.index(patient.age_group)

        self.age_groups = [i for i in range(len(self.age_groups))]

        self.operating_theaters = self._build(data["operating_theaters"], Operating_theaters)
        self.rooms = self._build(data["rooms"], Room)
        self.nurses = self._build(data["nurses"], Nurse)
        self.surgeons = self._build(data["surgeons"], Surgeon)

        gcd = 0
        for surgeon in self.surgeons:
            for t in surgeon.max_surgery_time:
                gcd = math.gcd(gcd, t)
        for ot in self.operating_theaters:
            for t in ot.availability:
                gcd = math.gcd(gcd, t)
        for patient in self.patients:
            if patient.optinal:
                gcd = math.gcd(gcd, patient.surgery_duration)

        for surgeon in self.surgeons:
            for i in range(len(surgeon.max_surgery_time)):
                surgeon.max_surgery_time[i] //= gcd

        for ot in self.operating_theaters:
            for i in range(len(ot.availability)):
                ot.availability[i] //= gcd

        for patient in self.patients:
            if patient.optinal:
                patient.surgery_duration //= gcd

        surgeon_map = {surgeon.id: surgeon for surgeon in self.surgeons}
        # Create copies where patient is an occupant or the surgeon has enough time in that day to make its surgery
        self.patient_copies = [
            PatientCopy(patient, day, self.days)
            for patient in self.patients
            for day in range(patient.surgery_release_day, patient.surgery_due_day + 1)
            #if (day + patient.length_of_stay <= self.days)
            if not patient.optinal or
            surgeon_map[patient.surgeon_id].max_surgery_time[day] >= patient.surgery_duration
        ]


def get_all_files(directory):
    """
    Get a list of all files in a directory, including symbolic links.
    If it is a symbolic link, return the absolute path to where it points.
    """
    all_files = []

    # Walk through the directory
    for root, _, files in os.walk(directory):
        for name in files:
            file_path = os.path.join(root, name)
            if os.path.islink(file_path):
                # If it is a symbolic link, add the absolute target path
                real_path = os.path.realpath(file_path)
                all_files.append(real_path)
            else:
                # If it is a regular file, add the absolute file path
                absolute_path = os.path.abspath(file_path)
                all_files.append(absolute_path)

    return all_files


def parser(inst):
    data = instance(inst)
    total_cap_room = 0
    for room in data.rooms:
        total_cap_room += room.capacity
    return data


def print_data(inst, data):

    print(inst.split("/")[-1])
    print(f"Time horizon: {data.days}")
    print(f"Patients: {len(data.patients)}")
    print(f"Occupants: {len(data.occupants)}")
    print(f"Nurses: {len(data.nurses)}")
    print(f"Skill levels: {data.skill_levels}")
    print(f"Rooms: {len(data.rooms)}")
    print(f"Operating theaters: {len(data.operating_theaters)}")
    print(f"Surgeons: {len(data.surgeons)}")
    print(f"Age Groups: {len(data.age_groups)}")
    print(f"Size constr 3: {len(data.patients)**2 * len(data.rooms) * data.days}")
    print(f"Size constr 12: {len(data.nurses) * len(data.patients) * data.days**2 * 3}")
    print(f"Patient per nurse: {len(data.patients) / len(data.nurses):.2f}")
    print(f"Patient per room: {len(data.patients) / len(data.rooms):.2f}")
    print(f"qtd: {len(data.nurses) * len(data.rooms) * data.days**3 / 6:.0f}")
    print()


if __name__ == "__main__":

    if len(sys.argv) == 2:
        print_data(sys.argv[1], parser(sys.argv[1]))

    else:
        print("Test instances:")
        inst = get_all_files("datasets/ihtc2024_test_dataset/")
        for i in inst:
            print_data(i, parser(i))

        print("\n\nCompetition instances:")
        inst = get_all_files("datasets/ihtc2024_competition_instances/")
        for i in inst:
            print_data(i, parser(i))
