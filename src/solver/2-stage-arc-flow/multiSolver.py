from base import *


def buildFirst(data, sets, output_dir, numSols, start):
    # Extract sets for clarity
    patientset = copy.deepcopy(sets["patients"])
    patient_incompatible_rooms = sets["patient_incompatible_rooms"]
    patientcopyset = sets["patient_copies"]
    patientcopyppset = sets["patient_copies_per_patient"]
    dayset = sets["days"]
    room_capacities = sets["room_capacities"]
    roomset = sets["rooms"]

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
    #Ends recomputation

    PatientAdmission = {
        (patient, day, room):
            model.addVar(lb=0, vtype=GRB.BINARY, name=f"PatientAdmission_{patient}_{day}_{room}")
        for patient, day in patientcopyset for room in rooms_by_patient[patient]
    }

    PatientToRoom = model.addVars([(patient, day, room)
                                   for patient in patientset
                                   for day in dayset
                                   for room in rooms_by_patient[patient]],
                                  lb=0,
                                  vtype=GRB.BINARY,
                                  name="PatientToRoom")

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

    
    # Compute item sizes for each surgeon, day, ot
    size_list_by_surgeon_day_ot = defaultdict(list)
    size_list_by_day_ot = defaultdict(list)
    for (patient, day), patientCopy in patientcopyset.items():
        if not patientCopy.optinal:
            continue
        surgeon = patientCopy.surgeon_id
        size = patientCopy.surgery_duration
        if surgeonset[surgeon].max_surgery_time[day] < size:
            continue

        for ot, otObj in otset.items():
            if otObj.availability[day] >= size:
                size_list_by_surgeon_day_ot[surgeon, day, ot].append(size)
                size_list_by_day_ot[day, ot].append(size)

    # Compute knapsack to produced reduced arc flow model to FlowSurgeon variables
    surgeon_graph_vertices = defaultdict(list)
    surgeon_graph_edges = defaultdict(list)
    for (surgeon, day, ot), size_list in size_list_by_surgeon_day_ot.items():
        size_list = sorted(size_list, reverse=True)
        vertex_list = set([0])
        edge_set = set()
        for w in size_list:
            new_vertex_list = vertex_list.copy()
            for v in vertex_list:
                if v + w <= surgeonset[surgeon].max_surgery_time[day]:
                    new_vertex_list.add(v + w)
                    edge_set.add((v, v + w))
            vertex_list = new_vertex_list

        surgeon_graph_vertices[surgeon, day, ot] = sorted(list(vertex_list))
        surgeon_graph_edges[surgeon, day, ot] = sorted(list(edge_set))

    FlowSurgeon = {
        (surgeon, day, u, v, ot):
            model.addVar(lb=0, vtype=GRB.BINARY, name=f"FlowSurgeon_{surgeon}_{day}_{u}_{v}_{ot}")
        for (surgeon, day, ot), edge_list in surgeon_graph_edges.items() for u, v in edge_list
    }

    # Compute knapsack to produced reduced arc flow model to FlowOT variables
    # Instead of add edges from u to T for each u, we compute which vertices u are endpoint
    # and add the flow conservation between S and the endpoint vertices
    ot_graph_vertices = defaultdict(list)
    ot_graph_end_vertices = defaultdict(list)
    ot_graph_edges = defaultdict(list)
    for (day, ot), size_list in size_list_by_day_ot.items():
        size_list = sorted(size_list, reverse=True)
        vertex_list = {0: True}
        edge_set = set()
        for w in size_list:
            new_vertex_list = vertex_list.copy()
            for v in vertex_list:
                if v + w <= otset[ot].availability[day]:
                    if v + w not in new_vertex_list:
                        new_vertex_list[v + w] = True
                    edge_set.add((v, v + w))
                    new_vertex_list[v] = False
            vertex_list = new_vertex_list

        ot_graph_vertices[day, ot] = sorted(list(vertex_list.keys()))
        ot_graph_end_vertices[day, ot] = sorted(list(v for v, val in vertex_list.items() if val))
        ot_graph_edges[day, ot] = sorted(list(edge_set))

    FlowOT = {
        (day, u, v, ot): model.addVar(lb=0, vtype=GRB.BINARY, name=f"FlowOT_{day}_{u}_{v}_{ot}")
        for (day, ot), edge_list in ot_graph_edges.items() for u, v in edge_list
    }

    surgeon_day_ots = defaultdict(set)
    for surgeon, day, ot in surgeon_graph_vertices:
        surgeon_day_ots[surgeon, day].add(ot)

    FlowSurgeonLevel = {
        (surgeon, day, v, ot1, ot2):
            model.addVar(lb=0,
                         vtype=GRB.BINARY,
                         name=f"FlowSurgeonLevel_{surgeon}_{day}_{v}_{ot1}_{ot2}")
        for (surgeon, day, ot1), vertexlist in surgeon_graph_vertices.items()
        for ot2 in surgeon_day_ots[surgeon, day]
        for v in vertexlist
        if ot1 < ot2 and v > 0 and v in surgeon_graph_vertices[surgeon, day, ot2]
    }

    FlowSurgeonStart = {
        (surgeon, day, 'S', 0, ot):
            model.addVar(lb=0, vtype=GRB.BINARY, name=f"FlowSurgeon_{surgeon}_{day}_S_0_{ot}")
        for surgeon, day, ot in surgeon_graph_vertices
    }

    FlowSurgeonEnd = {
        (surgeon, day, u, 'T', ot):
            model.addVar(lb=0, vtype=GRB.BINARY, name=f"FlowSurgeon_{surgeon}_{day}_{u}_T_{ot}")
        for (surgeon, day, ot), vertexset in surgeon_graph_vertices.items()
        for u in vertexset
        if u > 0
    }

    FlowOTStart = {
        (day, 'S', 0, ot): model.addVar(lb=0, vtype=GRB.BINARY, name=f"FlowOT_start_{day}_S_0_{ot}")
        for day, ot in ot_graph_vertices
    }

    rooms_by_patient_day = defaultdict(set)
    for patient, day, room in PatientAdmission:
        rooms_by_patient_day[(patient, day)].add(room)

    Gender = model.addVars(dayset, roomset, genderset, lb=0, vtype=GRB.BINARY, name="Gender")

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

    rooms_by_patient_day = defaultdict(set)
    for patient, day, room in PatientAdmission:
        rooms_by_patient_day[(patient, day)].add(room)
    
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

    model.update()
    
    patient_by_day_room_pr = defaultdict(set)
    for (patient, day2, room), var in PatientAdmission.items():
        for day in patientcopyset[patient, day2].stay_range:
            patient_by_day_room_pr[(day, room)].add(var)

    # Room capacity constraint
    for (day, room), patient_set_cur in patient_by_day_room_pr.items():
        model.addConstr(
            sum(patient_set_cur) <= room_capacities[room],
            name=f"room_capacity_{room}_{day}",
        )

    # Mandatory
    day_rooms_by_patient = defaultdict(set)
    for patient, day, room in PatientAdmission:
        day_rooms_by_patient[patient].add((day, room))
    for patient, patientsetObj in patientset.items():
        if not patientsetObj.mandatory:
            continue
        model.addConstr(
            sum(PatientAdmission[patient, day, room] for day, room in day_rooms_by_patient[patient])
            >= 1,
            name=f"Mandatory{patient}",
        )
    # Unique Admission
    for patient, patientObj in patientset.items():
        if not patientObj.optinal:
            continue
        model.addConstr(
            sum(PatientAdmission[patient, day, room] for day, room in day_rooms_by_patient[patient])
            <= 1,
            name=f"Unique{patient}",
        )

    UnscheduledVar = model.addVar(lb=0, vtype=GRB.INTEGER, name="Unscheduled")

    # S8
    model.addConstr(
        sum(1 - sum(PatientAdmission[patient, day, room]
                    for day, room in day_room_set)
            for patient, day_room_set in day_rooms_by_patient.items()) <= UnscheduledVar,
        name="Unscheduled_const",
    )
    
    
    # Start to add arc flow constraints
    surgeonflowvars_by_surgeon_size_day = defaultdict(list)
    for (surgeon, day, u, v, ot), var in FlowSurgeon.items():
        surgeonflowvars_by_surgeon_size_day[surgeon, v - u, day].append(var)

    patient_by_surgeon_size_day = defaultdict(set)
    for (patient, day), patientCopy in patientcopyset.items():
        if not patientCopy.optinal:
            continue
        patient_by_surgeon_size_day[(patientCopy.surgeon_id, patientCopy.surgery_duration,
                                     day)].add(patient)

    for (surgeon, size, day), patientlist in patient_by_surgeon_size_day.items():
        model.addConstr(sum(surgeonflowvars_by_surgeon_size_day[surgeon, size, day])
                        >= sum(PatientAdmission[patient, day, room]
                               for patient in patientlist
                               for room in rooms_by_patient_day[patient, day]),
                        name=f"DemandSurgeon_{surgeon}_{size}_{day}")

    surgeonflowvars_by_size_day_ot = defaultdict(list)
    for (surgeon, day, u, v, ot), var in FlowSurgeon.items():
        surgeonflowvars_by_size_day_ot[v - u, day, ot].append(var)

    otflowvars_by_size_day_ot = defaultdict(list)
    for (day, u, v, ot), var in FlowOT.items():
        otflowvars_by_size_day_ot[v - u, day, ot].append(var)

    for (size, day, ot), varlist in surgeonflowvars_by_size_day_ot.items():
        model.addConstr(sum(otflowvars_by_size_day_ot[size, day, ot]) >= sum(varlist),
                        name=f"DemandOT_{size}_{day}_{ot}")

    inflow_surgeon_day_vertex_ot = defaultdict(list)
    outflow_surgeon_day_vertex_ot = defaultdict(list)
    start_surgeon_day = defaultdict(list)
    end_surgeon_day = defaultdict(list)
    for (surgeon, day, u, v, ot), var in FlowSurgeon.items():
        outflow_surgeon_day_vertex_ot[surgeon, day, u, ot].append(var)
        inflow_surgeon_day_vertex_ot[surgeon, day, v, ot].append(var)

    for (surgeon, day, u, v, ot), var in FlowSurgeonStart.items():
        start_surgeon_day[surgeon, day].append(var)
        inflow_surgeon_day_vertex_ot[surgeon, day, v, ot].append(var)

    for (surgeon, day, u, v, ot), var in FlowSurgeonEnd.items():
        outflow_surgeon_day_vertex_ot[surgeon, day, u, ot].append(var)
        end_surgeon_day[surgeon, day].append(var)

    for (surgeon, day, u, ot1, ot2), var in FlowSurgeonLevel.items():
        outflow_surgeon_day_vertex_ot[surgeon, day, u, ot1].append(var)
        inflow_surgeon_day_vertex_ot[surgeon, day, u, ot2].append(var)

    for surgeon, day in start_surgeon_day:
        model.addConstr(sum(start_surgeon_day[surgeon, day]) == sum(end_surgeon_day[surgeon, day]),
                        name=f"Surgeon_TSBalance_{surgeon}_{day}")

    for surgeon, day in start_surgeon_day:
        model.addConstr(sum(start_surgeon_day[surgeon, day]) <= 1,
                        name=f"Surgeon_SourceLessThan_{surgeon}_{day}")

    for surgeon, day, u, ot in inflow_surgeon_day_vertex_ot:
        if (surgeon, day, u, ot) in outflow_surgeon_day_vertex_ot:
            model.addConstr(sum(inflow_surgeon_day_vertex_ot[surgeon, day, u, ot]) == sum(
                outflow_surgeon_day_vertex_ot[surgeon, day, u, ot]),
                            name=f"Surgeon_Balance_{surgeon}_{day}_{u}_{ot}")

    inflow_day_vertex_ot = defaultdict(list)
    outflow_day_vertex_ot = defaultdict(list)
    start_day_ot = defaultdict(list)
    for (day, u, v, ot), var in FlowOT.items():
        outflow_day_vertex_ot[day, u, ot].append(var)
        inflow_day_vertex_ot[day, v, ot].append(var)

    for (day, u, v, ot), var in FlowOTStart.items():
        inflow_day_vertex_ot[day, v, ot].append(var)
        start_day_ot[day, ot].append(var)

    for day, ot in start_day_ot:
        model.addConstr(sum(start_day_ot[day, ot]) == sum(
            sum(inflow_day_vertex_ot[day, u, ot]) for u in ot_graph_end_vertices[day, ot]),
                        name=f"OT_TSBalance_{day}_{ot}")

    for day, ot in start_day_ot:
        model.addConstr(sum(start_day_ot[day, ot]) <= 1, name=f"OT_SourceLessThan__{day}_{ot}")

    for day, u, ot in inflow_day_vertex_ot:
        if u not in ot_graph_end_vertices[day, ot]:
            model.addConstr(sum(inflow_day_vertex_ot[day, u,
                                                     ot]) == sum(outflow_day_vertex_ot[day, u, ot]),
                            name=f"OT_Balance_{day}_{u}_{ot}")
    # End arc flow

    # Define coefficients for the objective function
    mixed_age_weight = data.weights["room_mixed_age"]
    open_ot_weight = data.weights["open_operating_theater"]
    patient_delay_weight = data.weights["patient_delay"]
    unscheduled_optional_weight = data.weights["unscheduled_optional"]
    surgeon_transfer_weight = data.weights["surgeon_transfer"]

    delay_coefficients = {
        (patient, day, room): day - patientset[patient].surgery_release_day
        for patient, day, room in PatientAdmission
    }

    age_coefficients = {(room, day, age1, age2): age2 - age1 for room, day, age1, age2 in AgeGap}

    # Construct the objective function
    objective = (
        mixed_age_weight * sum(age_coefficients[idx] * AgeGap[idx] for idx in AgeGap) +
        open_ot_weight * sum(FlowOTStart[idx] for idx in FlowOTStart) +
        surgeon_transfer_weight * sum(FlowSurgeonLevel[idx] for idx in FlowSurgeonLevel) +
        patient_delay_weight * sum(delay_coefficients[idx] * PatientAdmission[idx]
                                    for idx in PatientAdmission) +
        unscheduled_optional_weight * UnscheduledVar)
    model.setObjective(objective, GRB.MINIMIZE)
    # Set the objective to minimize
    model.Params.TimeLimit = 250
    model.update()
    model.Params.Method = 3

    model.write(f"{output_dir}/model1.lp")
    # After building the model
    print(f"Number of variables: {model.numVars}")
    print(f"Number of constraints: {model.numConstrs}")

    model.Params.Threads = 4
    model.optimize()

    '''for var in Gender.values():
        var.lb = var.ub = round(var.Xn)
    model.update()
    model.optimize()'''
    return {'model' : model, 'FlowOTStart' : FlowOTStart, 'FlowSurgeon' : FlowSurgeon, 
        'PatientAdmission' : PatientAdmission, 'AgeGroup' : AgeGroup, 'AgeGap' : AgeGap, 'Gender' : Gender,
        'UnscheduledAmount' : UnscheduledVar.Xn, 'FlowSurgeonLevel' : FlowSurgeonLevel}


def buildThird(modelOld, PatientAdmission, sets, data, output_dir, timer, start, ub):
    patientset = sets["patients"]
    patientcopyset = sets["patient_copies"]
    patientcopyppset = sets["patient_copies_per_patient"]
    roomset = sets["rooms"]
    dayset = sets["days"]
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
        # print(*patientdayset)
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
    model.Params.Cutoff = ub - 1
    model.update()
    # After building the model
    print(f"Number of variables: {model.numVars}")
    print(f"Number of constraints: {model.numConstrs}")

    model.write(f"{output_dir}/model3.lp")

    # Optimize the model
    model.Params.Threads = 4
    model.optimize()
    return {'model' : model, 'MinSkillSlack' : MinSkillSlack, 'MaxNumNurse' : MaxNumNurse, 'PatientAdmission': PatientAdmission,
        'MaxWorkloadSlack' : MaxWorkloadSlack , 'NurseToRoom' : NurseToRoom, 'NurseToPatientShift': NurseToPatientShift}

def buildPatientToOT(PatientAdmission, FlowSurgeon, sets):
    patientset = copy.deepcopy(sets["patients"])

    # Criar o modelBipo
    modelBip = Model("BipartiteMatching")
    # Conjuntos de vértices
    patient_vertices = []
    surgeon_vertices = []

    for (surgeon, day, u, v, ot), var in FlowSurgeon.items():
        val = int(var.X + 0.5)
        for i in range(val):
            surgeon_vertices.append((surgeon, day, v - u, ot))

    for (patient, day, room), var in PatientAdmission.items():
        if var.Xn > 0.5 and patientset[patient].optinal:
            patient_vertices.append((patient, day, patientset[patient].surgery_duration))

    num_surgeons = len(surgeon_vertices)
    num_patients = len(patient_vertices)

    x = modelBip.addVars(num_surgeons, num_patients, vtype=GRB.BINARY, name="x")
    for i in range(num_surgeons):
        modelBip.addConstr(sum(x[i, j] for j in range(num_patients)) <= 1)
    for j in range(num_patients):
        modelBip.addConstr(sum(x[i, j] for i in range(num_surgeons)) <= 1)

    modelBip.update()
    for i, (surgeon, day1, size1, ot) in enumerate(surgeon_vertices):
        for j, (patient, day2, size2) in enumerate(patient_vertices):
            if day1 == day2 and size1 == size2 and patientset[patient].surgeon_id == surgeon:
                continue
            x[i, j].ub = 0

    modelBip.setObjective(sum(x[i, j] for i in range(num_surgeons) for j in range(num_patients)), GRB.MAXIMIZE)
    modelBip.Params.Threads = 4
    modelBip.optimize()
    patient_ot_sol = {}
    assert modelBip.status == GRB.OPTIMAL and modelBip.ObjVal == num_patients

    for i in range(num_surgeons):
        for j in range(num_patients):
            if x[i, j].Xn > 0.5:
                patient_ot_sol[patient_vertices[j][0]] = surgeon_vertices[i][-1]

    return {'model' : modelBip, 'patient_ot_sol' : patient_ot_sol}

def printOutput(model, PatientAdmission, AgeGap, MinSkillSlack, MaxNumNurse, MaxWorkloadSlack, FlowOTStart, FlowSurgeonLevel,
        UnscheduledAmount, patient_ot_sol, sets, data, output_dir):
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
        sum(age_coefficients[idx] * AgeGap[idx].Xn for idx in AgeGap),
    ))
    data.append((
        "RoomSkillLevel",
        nurse_skill_weight,
        sum(MinSkillSlack[idx].X for idx in MinSkillSlack),
    ))
    data.append((
        "ContinuityOfCare",
        continuity_weight,
        sum(MaxNumNurse[idx].X for idx in MaxNumNurse),
    ))
    data.append((
        "ExcessiveNurseWorkload",
        workload_weight,
        sum(MaxWorkloadSlack[idx].X for idx in MaxWorkloadSlack),
    ))
    data.append((
        "OpenOperatingTheater", open_ot_weight, sum(var.Xn for var in FlowOTStart.values())
    ))

    data.append((
        "SurgeonTransfer", surgeon_transfer_weight, sum(var.Xn for var in FlowSurgeonLevel.values()),
    ))

    delay_coefficients = {
        (patient, day, room): day - patientset[patient].surgery_release_day
        for patient, day, room in PatientAdmission
    }
    data.append(
        ("PatientDelay", patient_delay_weight,
            sum(delay_coefficients[idx] * PatientAdmission[idx].Xn for idx in PatientAdmission)))
    data.append(("UnscheduledOptional", unscheduled_optional_weight, UnscheduledAmount))

    print("\n\nCOSTS (weight X cost):")
    for name, weight, cost in data:
        print(f"{name:<30}{weight*cost:>7.0f} ({weight:>3} X {cost:>4.0f})")
    total_cost = sum(weight * cost for _, weight, cost in data)
    print(f"{'Total cost':<30}={total_cost}")


def multiSolver(data, sets, output_dir, timer, start):
    modelFirst = buildFirst(data, sets, output_dir, None, start)
    
    modelThird = None
    saveCnt = 0
    bestBound = float('inf')
    for cnt in range(modelFirst['model'].SolCount):
        if timer() - start > 590:
            break
        modelFirst['model'].setParam('SolutionNumber', cnt)

        firstObj = modelFirst['model'].PoolObjVal
        modelThirdN = buildThird(modelFirst['model'], modelFirst['PatientAdmission'], sets, data, output_dir, timer, start, bestBound - firstObj)

        if modelThirdN['model'].status != GRB.INFEASIBLE and bestBound > modelThirdN['model'].ObjVal + firstObj:
            bestBound = modelThirdN['model'].ObjVal  + firstObj
            modelThird = modelThirdN
            saveCnt = cnt
        break

    modelPatientOT = buildPatientToOT(modelFirst['PatientAdmission'], modelFirst['FlowSurgeon'], sets)

    printOutput(modelThird['model'], modelFirst['PatientAdmission'], modelFirst['AgeGap'], 
        modelThird['MinSkillSlack'], modelThird['MaxNumNurse'], modelThird["MaxWorkloadSlack"], modelFirst["FlowOTStart"], 
        modelFirst['FlowSurgeonLevel'], modelFirst["UnscheduledAmount"], modelPatientOT['patient_ot_sol'], sets, data, output_dir)

    return True