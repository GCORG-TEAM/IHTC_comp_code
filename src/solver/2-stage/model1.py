from base import *

from base import *
from timeit import default_timer as timer

def printOutput(model, PatientAdmission, AgeGap, MinSkillSlack, MaxNumNurse, MaxWorkloadSlack, FlowOTStart, SurgeonSumOT,
        UnscheduledAmount, patient_ot_sol, sets, data):
    print("Solution found:")

    patientset = sets["patients"]
    dayset = sets["days"]
    nurseset = sets["nurses"]

    out = to_json(model, dayset, nurseset, patient_ot_sol)
    with open(f"{output_dir}/out.json", "w") as fd:
        fd.write(out)

    mixed_age_weight = data.weights["room_mixed_age"]
    nurse_skill_weight = data.weights["room_nurse_skill"]
    continuity_weight = data.weights["continuity_of_care"]
    workload_weight = data.weights["nurse_eccessive_workload"]
    open_ot_weight = data.weights["open_operating_theater"]
    surgeon_transfer_weight = data.weights["surgeon_transfer"]
    patient_delay_weight = data.weights["patient_delay"]
    unscheduled_optional_weight = data.weights["unscheduled_optional"]
    
    age_coefficients = {(room, day, age1, age2): age2 - age1 for room, day, age1, age2 in AgeGap}
    # Compute the cost of each part of the objective
    data = []
    data.append((
        "RoomAgeMix",
        mixed_age_weight,
        sum(age_coefficients[idx] * AgeGap[idx].x for idx in AgeGap),
    ))
    data.append((
        "RoomSkillLevel",
        nurse_skill_weight,
        sum(MinSkillSlack[idx].x for idx in MinSkillSlack),
    ))
    data.append((
        "ContinuityOfCare",
        continuity_weight,
        sum(MaxNumNurse[idx].x for idx in MaxNumNurse),
    ))
    data.append((
        "ExcessiveNurseWorkload",
        workload_weight,
        sum(MaxWorkloadSlack[idx].x for idx in MaxWorkloadSlack),
    ))
    data.append((
        "OpenOperatingTheater", open_ot_weight, sum(var.x for var in FlowOTStart.values())
    ))

    data.append((
        "SurgeonTransfer", surgeon_transfer_weight, sum(val.x for val in SurgeonSumOT.values()),
    ))

    delay_coefficients = {
        (patient, day, room): day - patientset[patient].surgery_release_day
        for patient, day, room in PatientAdmission
    }
    data.append(
        ("PatientDelay", patient_delay_weight,
            sum(delay_coefficients[idx] * PatientAdmission[idx].x for idx in PatientAdmission)))
    data.append(("UnscheduledOptional", unscheduled_optional_weight, UnscheduledAmount))

    print("\n\nCOSTS (weight X cost):")
    for name, weight, cost in data:
        print(f"{name:<30}{weight*cost:>7.0f} ({weight:>3} X {cost:>4.0f})")
    total_cost = sum(weight * cost for _, weight, cost in data)
    print(f"{'Total cost':<30}={total_cost}")
    
def buildFirst(data, sets):
    # Extract sets for clarity
    
    patientset = copy.deepcopy(sets["patients"])
    patientcopyset = sets["patient_copies"]
    patientcopyppset = sets["patient_copies_per_patient"]
    patientcopypdset = sets["patient_copies_per_day"]
    dayset = sets["days"]
    room_capacities = sets["room_capacities"]

    roomset = sets["rooms"]
    patient_incompatible_rooms = sets["patient_incompatible_rooms"]

    genderset = sets["genders"]
    agegroupset = sets["age_groups"]

    surgeonset = sets["surgeons"]
    otset = sets["operating_theaters"]

    # Define the model
    model = Model("PatientAssignment")

    rooms_by_patient = {
        patient: {
            room for room in roomset if (patient, room) not in patient_incompatible_rooms and
            (patientObj.optinal or patientObj.room_id == room)
        } for patient, patientObj in patientset.items()
    }

    patients_by_room = {
        room: {
            patient
            for patient, patientObj in patientset.items()
            if (patient, room) not in patient_incompatible_rooms and
            (patientObj.optinal or patientObj.room_id == room)
        } for room in roomset
    }

    PatientAdmission = {
        (patient, day, room):
            model.addVar(vtype=GRB.BINARY, name=f"PatientAdmission_{patient}_{day}_{room}")
        for patient, day in patientcopyset for room in rooms_by_patient[patient]
    }

    PatientToRoom = model.addVars([(patient, day, room)
                                   for patient in patientset
                                   for day in dayset
                                   for room in rooms_by_patient[patient]],
                                  vtype=GRB.BINARY,
                                  name="PatientToRoom")

    # Define genders-related variables
    Gender = model.addVars(dayset, roomset, genderset, vtype=GRB.BINARY, name="GenderGroup")
        
    # Define age group-related variables
    AgeGroup = model.addVars(roomset, dayset, agegroupset, lb=0, vtype=GRB.BINARY, name="AgeGroup")

    AgeGap = {
        (room, day, age1, age2):
            model.addVar(lb=0, vtype=GRB.INTEGER, name=f"AgeGap_{room}_{day}_{age1}_{age2}")
        for room in roomset
        for day in dayset
        for age1 in agegroupset
        for age2 in agegroupset
        if age1 <= age2
    }

    
            
    # Constraint: Gender >= RoomVar
    for gender in genderset:
        for room in roomset:
            for patient in patients_by_room[room]:
                if patientset[patient].gender != gender:
                    continue
                for patientday in patientcopyppset[patient]:
                    for day in patientcopyset[patientday].stay_range:
                        model.addConstr(
                            Gender[day, room, gender] >= PatientAdmission[patient, patientday[1], room],
                            name=f"cons_gender_room_gt_{patient}_{day}_{room}_{gender}",
                        )

    for gender in genderset:
        for other_gender in genderset:
            if gender >= other_gender:
                continue
            for room in roomset:
                for day in dayset:
                    model.addConstr(
                        Gender[day, room, gender] + Gender[day, room, other_gender] <= 1,
                        name=f"no_gender_mix_{day}_{room}_{gender}_{other_gender}",
                    )

    # Constraint: AgeGroup >= RoomVar
    for agegroup in agegroupset:
        for room in roomset:
            for day in dayset:
                for patient in patients_by_room[room]:
                    for patienday in patientcopyppset[patient]:
                        if patientset[patient].age_group != agegroup or day not in patientcopyset[patienday].stay_range:
                            continue

                        model.addConstr(
                            AgeGroup[room, day, agegroup] >= PatientAdmission[patient, patienday[1], room],
                            name=f"cons_age_group_room_gt_{patient}_{day}_{room}_{agegroup}",
                        )

    for room, day, age1, age2 in AgeGap:
        for age3 in agegroupset:
            if age3 < age1 or age3 > age2:
                model.addConstr(
                    AgeGap[room, day, age1, age2] <= 1 - AgeGroup[room, day, age3],
                    name=f"cons_AgeGap_{day}_{room}_{age1}_{age2}_{age3}",
                )

    agegap_by_room_day = defaultdict(set)
    for room, day, age1, age2 in AgeGap:
        agegap_by_room_day[room, day].add((age1, age2))

    for room in roomset:
        for day in dayset:
            model.addConstr(
                sum(AgeGap[room, day, age1, age2]
                    for age1, age2 in agegap_by_room_day[room, day]) == 1,
                name=f"cons_AgeGroupEqOne_{day}_{room}",
            )

    PatientToOT = model.addVars(patientcopyset, otset, vtype=GRB.BINARY, name="PatientToOT")

    OpenOT = model.addVars(otset, dayset, vtype=GRB.BINARY, name="OpenOT")

    SurgeonToOTDay = model.addVars(surgeonset,
                                   otset,
                                   dayset,
                                   vtype=GRB.BINARY,
                                   name="SurgeonOTDayVar")

    SurgeonSumOT = model.addVars(surgeonset, dayset, vtype=GRB.INTEGER, name="SurgeonDayVar")

    UnscheduledVar = model.addVar(vtype=GRB.INTEGER, name="Unscheduled")

    # Constraints: Link PatientToRoom and PatientAdmission
    for patient in patientset:
        for day in dayset:
            for room in rooms_by_patient[patient]:
                valid_admission_sum = sum(
                    PatientAdmission[patientday[0], patientday[1], room]
                    for patientday in patientcopyppset[patient]
                    if day in patientcopyset[patientday].stay_range and (patientday[0], patientday[1],
                                                                         room) in PatientAdmission)
                model.addConstr(PatientToRoom[patient, day, room] == valid_admission_sum,
                                name=f"cons_copies_{patient}_{day}_{room}")

    # Constraint: Gender >= RoomVar
    for gender in genderset:
        for room in roomset:
            for day in dayset:
                for patient in patients_by_room[room]:
                    if patientset[patient].gender != gender:
                        continue

                    model.addConstr(
                        Gender[day, room, gender] >= PatientToRoom[patient, day, room],
                        name=f"cons_gender_room_gt_{patient}_{day}_{room}_{gender}",
                    )

    # Constraint: Gender <= sum(RoomVar for patients of that gender)
    for gender in genderset:
        for room in roomset:
            for day in dayset:
                model.addConstr(
                    Gender[day, room, gender] <= sum(PatientToRoom[patient, day, room]
                                                     for patient in patients_by_room[room]
                                                     if patientset[patient].gender == gender),
                    name=f"cons_gender_room_lt_{day}_{room}_{gender}",
                )

    for gender in genderset:
        for other_gender in genderset:
            if gender >= other_gender:
                continue
            for room in roomset:
                for day in dayset:
                    model.addConstr(Gender[day, room, gender] + Gender[day, room, other_gender]
                                    <= 1,
                                    name=f"no_gender_mix_{day}_{room}_{gender}_{other_gender}")


    patient_by_day_room_pr = defaultdict(set)
    for patient, day, room in PatientToRoom:
        patient_by_day_room_pr[(day, room)].add(patient)

    # Room capacity constraint
    for (day, room), patient_set_cur in patient_by_day_room_pr.items():
        model.addConstr(sum(PatientToRoom[patient, day, room] for patient in patient_set_cur)
                        <= room_capacities[room],
                        name=f"room_capacity_{room}")
        
    # 1. (H3) Surgeon Overtime
    patient_room_by_day = defaultdict(set)
    for patient, day, room in PatientAdmission:
        patient_room_by_day[day].add((patient, room))

    for surgeon in surgeonset:
        for day, patient_room_set in patient_room_by_day.items():
            # Add the constraint
            model.addConstr(sum(
                patientset[patient].surgery_duration * PatientAdmission[patient, day, room]
                for patient, room in patient_room_set
                if patientset[patient].surgeon_id == surgeon and patientset[patient].optinal)
                            <= sets["surgeon_max_time"][surgeon, day],
                            name=f"SurgeonOvertime_{surgeon}_{day}")

    # 2. (H4) OT Overtime
    for ot in otset:
        for day in dayset:
            model.addConstr(sum(patientset[patient].surgery_duration * PatientToOT[patient, day, ot]
                                for patient, day in patientcopypdset[day]
                                if patientset[patient].optinal) <= otset[ot].availability[day],
                            name=f"OTOvertime_{ot}_{day}")

    # 3. (S5) Open OTs
    for patient, day in patientcopyset:
        if not patientset[patient].optinal:
            continue
        for ot in otset:
            model.addConstr(OpenOT[ot, day] >= PatientToOT[patient, day, ot],
                            name=f"OpenOT_{ot}_{day}_{patient}")

    rooms_by_patient_day = defaultdict(set)
    for patient, day, room in PatientAdmission:
        rooms_by_patient_day[(patient, day)].add(room)

    ot_by_patient_day = defaultdict(set)
    for patient, day, ot in PatientToOT:
        ot_by_patient_day[(patient, day)].add(ot)

    for patientday in patientcopyset:
        if not patientset[patientday[0]].optinal:
            continue
        model.addConstr(sum(
            PatientAdmission[patientday[0], patientday[1], room]
            for room in rooms_by_patient_day[patientday]) == sum(
                PatientToOT[patientday[0], patientday[1], ot] for ot in ot_by_patient_day[patientday]),
                        name=f"AdmissionOT_{patient}_{day}")

    # S6
    for patient, day in patientcopyset:
        if not patientset[patient].optinal:
            continue
        for room in rooms_by_patient_day[(patient, day)]:
            for ot in ot_by_patient_day[(patient, day)]:
                model.addConstr(SurgeonToOTDay[patientset[patient].surgeon_id, ot,
                                               day] >= PatientAdmission[patient, day, room] +
                                PatientToOT[patient, day, ot] - 1,
                                name=f"SurgeonDayOTConst_{surgeon}_{ot}_{day}_{patient}")

    for surgeon in surgeonset:
        for day in dayset:
            model.addConstr(SurgeonSumOT[surgeon, day]
                            >= sum(SurgeonToOTDay[surgeon, ot, day] for ot in otset) - 1,
                            name=f"SurgeonSumOT_{surgeon, day}")

    # Mandatory
    day_rooms_by_patient = defaultdict(set)
    for patient, day, room in PatientAdmission:
        day_rooms_by_patient[patient].add((day, room))
    for patient, patientsetObj in patientset.items():
        if not patientsetObj.mandatory:
            continue
        model.addConstr(sum(
            PatientAdmission[patient, day, room] for day, room in day_rooms_by_patient[patient])
                        >= 1,
                        name=f"Mandatory{patient}")
    # Unique Admission
    for patient, patientObj in patientset.items():
        if not patientObj.optinal:
            continue
        model.addConstr(sum(
            PatientAdmission[patient, day, room] for day, room in day_rooms_by_patient[patient])
                        <= 1,
                        name=f"Unique{patient}")

    # S8
    model.addConstr(sum(1 - sum(PatientAdmission[patient, day, room]
                                for day, room in day_room_set)
                        for patient, day_room_set in day_rooms_by_patient.items())
                    <= UnscheduledVar,
                    name="Unscheduled_const")

    # Define coefficients for the objective function
    mixed_age_weight = data.weights['room_mixed_age']
    open_ot_weight = data.weights["open_operating_theater"]
    surgeon_transfer_weight = data.weights["surgeon_transfer"]
    patient_delay_weight = data.weights["patient_delay"]
    unscheduled_optional_weight = data.weights["unscheduled_optional"]
    
    delay_coefficients = {
        (patient, day, room): day - patientset[patient].surgery_release_day
        for patient, day, room in PatientAdmission
    }
    
    age_coefficients = {(room, day, age1, age2): age2 - age1 for room, day, age1, age2 in AgeGap}

    # Construct the objective function
    objective = (
        mixed_age_weight * sum(age_coefficients[idx] * AgeGap[idx] for idx in AgeGap)
        + open_ot_weight * sum(OpenOT[tuple(idx)] for idx in OpenOT)
        + surgeon_transfer_weight * sum(SurgeonSumOT[tuple(idx)] for idx in SurgeonSumOT)
        + patient_delay_weight * sum(delay_coefficients[idx] * PatientAdmission[idx] for idx in PatientAdmission)
        + unscheduled_optional_weight * UnscheduledVar
    )

    # Set the objective to minimize
    model.setObjective(objective, GRB.MINIMIZE)
    model.Params.Method = 3
    model.Params.TimeLimit = 250

    model.update()
    # After building the model
    print(f"Number of variables: {model.numVars}")
    print(f"Number of constraints: {model.numConstrs}")

    model.write(f"{output_dir}/model.lp")

    # Optimize the model
    model.Params.Threads = 4
    model.optimize()
    
    patient_ot = {p : ot for (p, day, ot), var in PatientToOT.items() if var.X > 1e-5}
    
    return {'model' : model, 'OpenOT' : OpenOT, 'SurgeonSumOT' : SurgeonSumOT, 
        'PatientAdmission' : PatientAdmission, 'AgeGroup' : AgeGroup, 'AgeGap' : AgeGap, 'Gender' : Gender,
        'UnscheduledAmount' : UnscheduledVar.Xn, 'patient_ot_sol' : patient_ot}

def buildSecond(modelOld, PatientAdmission, sets, data, output_dir, timer, start):
    patientset = sets["patients"]
    patientcopyset = sets["patient_copies"]
    patientcopyppset = sets["patient_copies_per_patient"]
    roomset = sets["rooms"]
    nurseset = sets["nurses"]
    shiftset = sets["shifts"]

    valuesAdmission = {idx : var.Xn for idx, var in PatientAdmission.items()}
    model = modelOld.copy()
    model.setParam('PoolSolutions',1)
    model.setParam('PoolSearchMode',0)
    PatientAdmission = {(patient, day, room) : model.getVarByName(f'PatientAdmission_{patient}_{day}_{room}') for patient, day, room in PatientAdmission}

    for var in model.getVars():
        if "Flow" in var.VarName:
            var.lb = var.ub = round(modelOld.getVarByName(var.varName).Xn)

    for idx, val in valuesAdmission.items():
        PatientAdmission[idx].ub = PatientAdmission[idx].lb = round(val)

    PatientAdmission = {idx: var for idx, var in PatientAdmission.items() if valuesAdmission[idx] > 0.5}

    model.update()

    patientcopyset = {
        (patient, day): patientcopyset[patient, day] for patient, day, room in PatientAdmission
    }

    NurseToPatientShift = {
        (nurse, patientday[0], patientday[1], shift.id):
            model.addVar(lb=0,
                         vtype=GRB.BINARY,
                         name=f"NurseToPatientShift_{nurse}_{patientday}_{shift.id}")
        for nurse in nurseset
        for shift in nurseset[nurse].working_shifts
        for patientday, patientCopy in patientcopyset.items()
        if shift.day in patientCopy.stay_range
    }

    nurse_patient_indices = {idx[0:3] for idx in NurseToPatientShift}

    NurseToPatient = model.addVars(nurse_patient_indices,
                                   lb=0,
                                   vtype=GRB.BINARY,
                                   name="NurseToPatient")

    min_skill_indices = {idx[1:] for idx in NurseToPatientShift}
    MinSkillSlack = model.addVars(min_skill_indices,
                                  lb=0,
                                  vtype=GRB.CONTINUOUS,
                                  name="MinSkillSlack")

    for patient, day_p, room in PatientAdmission:
        for day in patientcopyset[patient, day_p].stay_range:
            for shift in range(3 * day, 3 * (day + 1)):
                assert (patient, day_p, shift) in MinSkillSlack

    MaxNumNurse = model.addVars(patientcopyset, lb=0, vtype=GRB.INTEGER, name="MaxNumNurse")

    MaxWorkloadSlack = {
        (nurse, shift.id):
            model.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"MaxWorkloadSlack_{nurse}_{shift.id}")
        for nurse in nurseset for shift in nurseset[nurse].working_shifts
    }

    NurseToRoom = {
        (nurse, room, shift.id):
            model.addVar(lb=0, vtype=GRB.BINARY, name=f"NurseToRoom_{nurse}_{room}_{shift.id}")
        for nurse in nurseset for room in roomset for shift in nurseset[nurse].working_shifts
    }

    nurses_by_shift = defaultdict(set)
    for nurse, _, _, shift in NurseToPatientShift:
        nurses_by_shift[shift].add(nurse)
    # S2: Minimum skill level
    for nurse, patient, day, shift in NurseToPatientShift:
        patientCopy = patientcopyset[(patient, day)]
        if nurseset[nurse].skill_level >= patientCopy.skill_level_required[shift]:
            continue
        model.addConstr(
            nurseset[nurse].skill_level + MinSkillSlack[patient, day, shift]
            >= NurseToPatientShift[nurse, patient, day, shift] *
            patientCopy.skill_level_required[shift],
            name=f"MinSkillSlack_{nurse}_{patient}_{day}_{shift}",
        )

    # Defining variable NurseToPatient
    for nurse, patient, day, shift in NurseToPatientShift:
        model.addConstr(
            NurseToPatient[nurse, patient, day] >= NurseToPatientShift[nurse, patient, day, shift],
            name=f"link_NurseToPatient_{nurse}_{patient}_{day}",
        )

    nurses_by_patientday_indices = defaultdict(set)

    for nurse, patient, day in NurseToPatient:
        nurses_by_patientday_indices[(patient, day)].add(nurse)

    # S3: Continuity of care
    for patient, day in patientcopyset:
        model.addConstr(
            sum(NurseToPatient[nurse, patient, day]
                for nurse in nurses_by_patientday_indices[patient, day]) <= MaxNumNurse[patient, day],
            name=f"ContinuityOfCare_{patient}",
        )
    patientday_by_nurse_shift = defaultdict(set)

    for nurse, patient, day, shift in NurseToPatientShift:
        patientday_by_nurse_shift[(nurse, shift)].add((patient, day))

    # S4: Maximum workload
    for (nurse, shift), patientdayset in patientday_by_nurse_shift.items():
        # print(nurse, shift)
        # print(patientday[0], patientday[1]set)
        model.addConstr(
            sum(patientcopyset[patientday].workload_produced[shift] *
                NurseToPatientShift[nurse, patientday[0], patientday[1], shift] for patientday in patientdayset)
            <= nurseset[nurse].shift_by_id[shift].max_load + MaxWorkloadSlack[nurse, shift],
            name=f"MaxWorkload_{nurse}_{shift}",
        )

    # Limitation of one nurse per room
    for room in roomset:
        for shift in shiftset:
            model.addConstr(
                sum(NurseToRoom[nurse, room, shift] for nurse in nurses_by_shift[shift]) <= 1,
                name=f"OneNursePerRoom_{room}_{shift}",
            )

    # Constraint: Nurse-to-Room Assignment
    # If there is at least one patient in the room during a shift, there must be at least one nurse assigned to that room.
    for patient, day2, room in PatientAdmission:
        for day in patientcopyset[patient, day2].stay_range:
            for shift in [
                    shiftA for shiftA in shiftset if shiftA >= 3 * day and shiftA < 3 * (day + 1)
            ]:
                model.addConstr(
                    sum(NurseToRoom[nurse, room, shift] for nurse in nurses_by_shift[shift])
                    >= PatientAdmission[patient, day2, room],
                    name=f"NurseToRoom_{nurse}_{room}_{shift}_{patient}",
                )

    # Constraint: Nurse-to-Patient Assignment
    # If a nurse is in the room and the patient is in the same room, the nurse must be caring for that patient during the shift.
    for nurse, patient, day, shift in NurseToPatientShift:
        for room in roomset:
            if (patient, day, room) not in PatientAdmission:
                continue
            assert shift//3 in patientcopyset[patient, day].stay_range
            model.addConstr(NurseToPatientShift[nurse, patient, day,
                                                shift] >= NurseToRoom[nurse, room, shift] +
                            PatientAdmission[patient, day, room] - 1,
                            name=f"NurseToPatientShift_{nurse}_{room}_{shift}_{patient}_{day}")

    # Set the objective to minimize
    #model.Params.TimeLimit = 590 - round(timer() - start)
    model.Params.TimeLimit = 590 - round(timer() - start)

    nurse_skill_weight = data.weights["room_nurse_skill"]
    continuity_weight = data.weights["continuity_of_care"]
    workload_weight = data.weights["nurse_eccessive_workload"]
    
    objective = (nurse_skill_weight * sum(MinSkillSlack[idx] for idx in MinSkillSlack) +
                 continuity_weight * sum(MaxNumNurse[idx] for idx in MaxNumNurse) +
                 workload_weight * sum(MaxWorkloadSlack[idx] for idx in MaxWorkloadSlack))

    model.setObjective(objective, GRB.MINIMIZE)
    model.update()
    # After building the model
    print(f"Number of variables: {model.numVars}")
    print(f"Number of constraints: {model.numConstrs}")

    model.write(f"{output_dir}/model2.lp")

    # Optimize the model
    model.Params.Threads = 4
    model.optimize()
    return {'model' : model, 'MinSkillSlack' : MinSkillSlack, 'MaxNumNurse' : MaxNumNurse, 'PatientAdmission': PatientAdmission,
        'MaxWorkloadSlack' : MaxWorkloadSlack , 'NurseToRoom' : NurseToRoom, 'NurseToPatientShift': NurseToPatientShift}

def main(inst, output_dir):
    data = parser(inst)
    sets = extract_sets(data)
    modelFirst = buildFirst(data, sets)
    
    modelSecond = buildSecond(modelFirst['model'], modelFirst['PatientAdmission'], sets, data, output_dir, timer, start)
    
    printOutput(modelSecond['model'], modelFirst['PatientAdmission'], modelFirst['AgeGap'], 
        modelSecond['MinSkillSlack'], modelSecond['MaxNumNurse'], modelSecond["MaxWorkloadSlack"], modelFirst["OpenOT"], modelFirst["SurgeonSumOT"],  
        modelFirst["UnscheduledAmount"], modelFirst['patient_ot_sol'], sets, data)

if __name__ == "__main__":
    start = timer()
    instPath = sys.argv[1]
    instName = instPath.split("/")[-1].split(".")[0]
    instType = instPath.split("/")[-2].split("_")[-2]
    output_dir = os.path.join(base_dir, f"../results/{instType}_instances/{instName}_output")
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    main(instPath, output_dir)

    end = timer()
    print(f"Elapsed Time: {end - start} seconds") # Time in seconds, e.g. 5.38091952400282
