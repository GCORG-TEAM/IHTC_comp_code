from base import *

from base import *
from timeit import default_timer as timer

def computeRoomGenders(patientset, roomset, genderset, room_capacities, dayset):
    rooms_gender = {r : {'A', 'B'} for r in roomset}
    for patientObj in patientset.values():
        if not patientObj.optinal:
            if len(rooms_gender[patientObj.room_id]) == 1:
                assert patientObj.gender in rooms_gender[patientObj.room_id]

            rooms_gender[patientObj.room_id] = {patientObj.gender}

    for gender in genderset:
        room_capacities[gender] = 0
    
    max_day = max(dayset)
    genderCnt = {'A' : 0, 'B' : 0}
    for patientObj in patientset.values():
        genderCnt[patientObj.gender] += 1
    
    for room, genderlist in rooms_gender.items():
        genderlist = list(genderlist)
        if len(genderlist) > 1:
            continue

        gender = genderlist[0]
        room_capacities[gender] += room_capacities[room]

    print(room_capacities)
    print(rooms_gender)
    print(genderCnt)
    for room, genderlist in rooms_gender.items():
        genderlist = list(genderlist)
        if len(genderlist) == 1:
            continue
        
        gender = genderlist[0]
        genderOther = 'A' if gender == 'B' else 'B'
        if room_capacities[genderOther] != 0 and room_capacities[gender]/room_capacities[genderOther] <= genderCnt[gender] / genderCnt[genderOther]:
            room_capacities[gender] += room_capacities[room]
            rooms_gender[room] = {gender}
        else:
            room_capacities[genderOther] += room_capacities[room]
            rooms_gender[room] = {genderOther}
    
    rooms_by_gender = {gender : list() for gender in genderset}
    for room, genderlist in rooms_gender.items():
        rooms_by_gender[list(genderlist)[0]].append(room)
    
    gender1 = 'A'
    gender2 = 'B'
    if genderCnt[gender1] < genderCnt[gender2]:
        gender1, gender2 = gender2, gender1
    
    rooms_by_gender2 = copy.deepcopy(rooms_by_gender)
    to_change_gender = set()
    while room_capacities[gender1] * genderCnt[gender2] > genderCnt[gender1] * room_capacities[gender2]:
        min_cap = min((room_capacities[room], room) for room in rooms_by_gender2[gender1])
        if (room_capacities[gender1] * genderCnt[gender2]  > genderCnt[gender1] * room_capacities[gender2]
        and (room_capacities[gender1] - min_cap[0]) * genderCnt[gender2] < genderCnt[gender1] * room_capacities[gender2] + min_cap[0]):
            break
        room = min_cap[1]
        to_change_gender.add(room)
        rooms_by_gender2[gender1].remove(room)
        room_capacities[gender1] -= min_cap[0]
        room_capacities[gender2] += min_cap[0]

    while room_capacities[gender1] / room_capacities[gender2] < genderCnt[gender1] / genderCnt[gender2]:
        if len(rooms_by_gender2[gender2]) == 0:
            break
        min_cap = min((room_capacities[room], room) for room in rooms_by_gender2[gender2])
        if (room_capacities[gender1] / room_capacities[gender2] < genderCnt[gender1] / genderCnt[gender2] 
        and (room_capacities[gender1] + min_cap[0]) / (room_capacities[gender2] - min_cap[0]) > genderCnt[gender1] / genderCnt[gender2]):
            break
        room = min_cap[1]
        to_change_gender.add(room)
        rooms_by_gender2[gender2].remove(room)
        room_capacities[gender1] += min_cap[0]
        room_capacities[gender2] -= min_cap[0]

    max_day_occupant = 0
    for patientObj in patientset.values():
        if patientObj.room_id in to_change_gender:
            max_day_occupant = max(max_day_occupant, patientObj.length_of_stay)
    

    gender_room_capacities_by_day = { gender : [0 for day in dayset] for gender in genderset}
    
    for gender in genderset:
        otherGender = 'A' if gender == 'B' else 'B'
        for room in rooms_by_gender[gender]:
            for day in dayset:
                if room in to_change_gender and day >= max_day_occupant:
                    gender_room_capacities_by_day[otherGender][day] += room_capacities[room]
                else:
                    gender_room_capacities_by_day[gender][day] += room_capacities[room]
    print(gender_room_capacities_by_day)
    return gender_room_capacities_by_day

def buildFirst(data, sets, output_dir):
    # Extract sets for clarity
    patientset = copy.deepcopy(sets["patients"])
    patientcopyset = sets["patient_copies"]
    patientcopyppset = sets["patient_copies_per_patient"]
    dayset = sets["days"]
    room_capacities = sets["room_capacities"]

    genderset = sets["genders"]
    agegroupset = sets["age_groups"]

    surgeonset = sets["surgeons"]
    otset = sets["operating_theaters"]

    # Define the model
    model = Model("PatientAssignment")

    # Compute the room capacity for the 'gender rooms'
    gender_room_capacities_by_day = computeRoomGenders(patientset, sets["rooms"], genderset, room_capacities, dayset)

    # Starts recomputation of the information stored in the patients about the rooms
    # Each gender room has its id equals to the gender
    for patient, patientObj in patientset.items():
        patientObj.room_id = patientObj.gender
    
    rooms_by_patient = {patient : {patientObj.room_id}  for patient, patientObj in patientset.items()}
    roomset = genderset

    patients_by_room = {
        room: {
            patient
            for patient, patientObj in patientset.items()
            if patientObj.room_id == room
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

    # Compute item sizes for each surgeon, day
    size_list_by_surgeon_day = defaultdict(list)
    size_list_by_day = defaultdict(list)
    max_ot_size_by_day = {day : 0 for day in dayset}
    for otObj in otset.values():
        for day in dayset:
            max_ot_size_by_day[day] = max(max_ot_size_by_day[day], otObj.availability[day])

    for (patient, day), patientCopy in patientcopyset.items():
        if not patientCopy.optinal:
            continue
        surgeon = patientCopy.surgeon_id
        size = patientCopy.surgery_duration
        if surgeonset[surgeon].max_surgery_time[day] < size:
            continue

        size_list_by_surgeon_day[surgeon, day].append(size)
        size_list_by_day[day].append(size)

    # Compute knapsack to produced reduced arc flow model to FlowSurgeon variables
    surgeon_graph_vertices = defaultdict(list)
    surgeon_graph_edges = defaultdict(list)
    for (surgeon, day), size_list in size_list_by_surgeon_day.items():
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

        surgeon_graph_vertices[surgeon, day] = sorted(list(vertex_list))
        surgeon_graph_edges[surgeon, day] = sorted(list(edge_set))

    FlowSurgeon = {
        (surgeon, day, u, v):
            model.addVar(lb=0, vtype=GRB.BINARY, name=f"FlowSurgeon_{surgeon}_{day}_{u}_{v}")
        for (surgeon, day), edge_list in surgeon_graph_edges.items() for u, v in edge_list
    }

    # Compute knapsack to produced reduced arc flow model to FlowOT variables
    # Instead of add edges from u to T for each u, we compute which vertices u are endpoint
    # and add the flow conservation between S and the endpoint vertices
    ot_graph_vertices = defaultdict(list)
    ot_graph_edges = defaultdict(list)
    for day, size_list in size_list_by_day.items():
        size_list = sorted(size_list, reverse=True)
        vertex_list = {0: True}
        edge_set = set()
        for w in size_list:
            new_vertex_list = vertex_list.copy()
            for v in vertex_list:
                if v + w <= max_ot_size_by_day[day]:
                    if v + w not in new_vertex_list:
                        new_vertex_list[v + w] = True
                    edge_set.add((v, v + w))
                    new_vertex_list[v] = False
            vertex_list = new_vertex_list

        ot_graph_vertices[day] = sorted(list(vertex_list.keys()))
        ot_graph_edges[day] = sorted(list(edge_set))
    

    FlowOT = {
        (day, u, v): model.addVar(lb=0, vtype=GRB.INTEGER, name=f"FlowOT_{day}_{u}_{v}")
        for day, edge_list in ot_graph_edges.items() for u, v in edge_list
    }

    FlowSurgeonStart = {
        (surgeon, day, 'S', 0):
            model.addVar(lb=0, vtype=GRB.BINARY, name=f"FlowSurgeon_{surgeon}_{day}_S_0")
        for surgeon, day in surgeon_graph_vertices
    }

    FlowSurgeonEnd = {
        (surgeon, day, u, 'T'):
            model.addVar(lb=0, vtype=GRB.BINARY, name=f"FlowSurgeon_{surgeon}_{day}_{u}_T")
        for (surgeon, day), vertexset in surgeon_graph_vertices.items()
        for u in vertexset
        if u > 0
    }

    FlowOTStart = {
        (day, 'S', 0): model.addVar(lb=0, vtype=GRB.INTEGER, name=f"FlowOT_start_{day}_S_0")
        for day in ot_graph_vertices
    }

    FlowOTEnd = {
        (day, u, 'T'):
            model.addVar(lb=0, vtype=GRB.INTEGER, name=f"FlowOT_end_{day}_{u}_T")
        for day, vertexset in ot_graph_vertices.items()
        for u in vertexset
        if u > 0
    }

    rooms_by_patient_day = defaultdict(set)
    for patient, day, room in PatientAdmission:
        rooms_by_patient_day[(patient, day)].add(room)

    UnscheduledVar = model.addVar(lb=0, vtype=GRB.INTEGER, name="Unscheduled")

    # Constraints: Link PatientToRoom and PatientAdmission
    for patient in patientset:
        for day in dayset:
            for room in rooms_by_patient[patient]:
                valid_admission_sum = sum(
                    PatientAdmission[patientday[0], patientday[1], room]
                    for patientday in patientcopyppset[patient]
                    if day in patientcopyset[patientday].stay_range and (patientday[0], patientday[1],
                                                                         room) in PatientAdmission)
                model.addConstr(
                    PatientToRoom[patient, day, room] == valid_admission_sum,
                    name=f"cons_copies_{patient}_{day}_{room}",
                )

    # Constraint: AgeGroup >= RoomVar
    for agegroup in agegroupset:
        for room in roomset:
            for day in dayset:
                for patient in patients_by_room[room]:
                    if patientset[patient].age_group != agegroup:
                        continue

                    model.addConstr(
                        AgeGroup[room, day, agegroup] >= PatientToRoom[patient, day, room],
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

    patient_by_day_room_pr = defaultdict(set)
    for patient, day, room in PatientToRoom:
        patient_by_day_room_pr[(day, room)].add(patient)

    # Room capacity constraint
    for (day, room), patient_set_cur in patient_by_day_room_pr.items():
        model.addConstr(
            sum(PatientToRoom[patient, day, room] for patient in patient_set_cur)
            <= gender_room_capacities_by_day[room][day],
            name=f"room_capacity_{room}",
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

    # S8
    model.addConstr(
        sum(1 - sum(PatientAdmission[patient, day, room]
                    for day, room in day_room_set)
            for patient, day_room_set in day_rooms_by_patient.items()) <= UnscheduledVar,
        name="Unscheduled_const",
    )

    # Start to add arc flow constraints
    surgeonflowvars_by_surgeon_size_day = defaultdict(list)
    for (surgeon, day, u, v), var in FlowSurgeon.items():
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

    surgeonflowvars_by_size_day = defaultdict(list)
    for (surgeon, day, u, v), var in FlowSurgeon.items():
        surgeonflowvars_by_size_day[v - u, day].append(var)

    otflowvars_by_size_day = defaultdict(list)
    for (day, u, v), var in FlowOT.items():
        otflowvars_by_size_day[v - u, day].append(var)

    for (size, day), varlist in surgeonflowvars_by_size_day.items():
        model.addConstr(sum(otflowvars_by_size_day[size, day]) >= sum(varlist),
                        name=f"DemandOT_{size}_{day}")

    inflow_surgeon_day_vertex = defaultdict(list)
    outflow_surgeon_day_vertex = defaultdict(list)
    start_surgeon_day = defaultdict(list)
    end_surgeon_day = defaultdict(list)
    for (surgeon, day, u, v), var in FlowSurgeon.items():
        outflow_surgeon_day_vertex[surgeon, day, u].append(var)
        inflow_surgeon_day_vertex[surgeon, day, v].append(var)

    for (surgeon, day, u, v), var in FlowSurgeonStart.items():
        start_surgeon_day[surgeon, day].append(var)
        inflow_surgeon_day_vertex[surgeon, day, v].append(var)

    for (surgeon, day, u, v), var in FlowSurgeonEnd.items():
        outflow_surgeon_day_vertex[surgeon, day, u].append(var)
        end_surgeon_day[surgeon, day].append(var)

    for surgeon, day in start_surgeon_day:
        model.addConstr(sum(start_surgeon_day[surgeon, day]) == sum(end_surgeon_day[surgeon, day]),
                        name=f"Surgeon_TSBalance_{surgeon}_{day}")

    for surgeon, day in start_surgeon_day:
        model.addConstr(sum(start_surgeon_day[surgeon, day]) <= 1,
                        name=f"Surgeon_SourceLessThan_{surgeon}_{day}")

    for surgeon, day, u in inflow_surgeon_day_vertex:
        if (surgeon, day, u) in outflow_surgeon_day_vertex:
            model.addConstr(sum(inflow_surgeon_day_vertex[surgeon, day, u]) == sum(
                outflow_surgeon_day_vertex[surgeon, day, u]),
                            name=f"Surgeon_Balance_{surgeon}_{day}_{u}")

    inflow_day_vertex = defaultdict(list)
    outflow_day_vertex = defaultdict(list)
    start_day = defaultdict(list)
    end_day = defaultdict(list)
    for (day, u, v), var in FlowOT.items():
        outflow_day_vertex[day, u].append(var)
        inflow_day_vertex[day, v].append(var)

    for (day, u, v), var in FlowOTStart.items():
        inflow_day_vertex[day, v].append(var)
        start_day[day].append(var)

    for (day, u, v), var in FlowOTEnd.items():
        outflow_day_vertex[day, u].append(var)
        end_day[day].append(var)

    for day in start_day:
        model.addConstr(sum(start_day[day]) == sum(end_day[day]),
                        name=f"OT_TSBalance_{day}")

    for day, u in inflow_day_vertex:
        model.addConstr(sum(inflow_day_vertex[day, u]) == sum(outflow_day_vertex[day, u]),
                        name=f"OT_Balance_{day}_{u}")
    
    capacities_cuts_ot = {(day, size) : 0 for day in dayset for size in range(1, max_ot_size_by_day[day] + 1)}
    for day in dayset:
        for otObj in otset.values():
            for size in range(1, otObj.availability[day] + 1):
                capacities_cuts_ot[day, size] += 1
    
    for day in dayset:
        for size in range(1, max_ot_size_by_day[day] + 1):
            model.addConstr(
                sum(var for (day1, u, v), var in FlowOTEnd.items() if u >= size and day1 == day) <= capacities_cuts_ot[day, size],
                            name=f"OT_Capacity_{day}_{size}")

    # End arc flow

    '''
    max_shift = (max(dayset) + 1) * 3
    max_worload_nurses = {shift : 0 for shift in range(max_shift)}
    nurseset = sets['nurses']

    for nurse in nurseset.values():
        for shift in nurse.working_shifts:
            max_worload_nurses[shift.id] += shift.max_load

    workload_vars = {
        shift : model.addVar(lb=0, vtype=GRB.INTEGER, name=f"Shift_{shift}")
        for shift in max_worload_nurses
    }
    model.update()
    patient_admission_by_shift = defaultdict(set)
    for (patient, day, room), var in PatientAdmission.items():
        patientObj = patientcopyset[patient, day]
        for day in patientObj.stay_range:
            for shift in range(3 * day, 3 * (day + 1)):
                patient_admission_by_shift[shift].add((patientObj.workload_produced[shift], var))

    for shift, var in workload_vars.items():
        model.addConstr(var + max_worload_nurses[shift] >= sum(coef * var for coef, var in patient_admission_by_shift[shift]))
    '''

    # Define coefficients for the objective function
    mixed_age_weight = data.weights["room_mixed_age"]
    open_ot_weight = data.weights["open_operating_theater"]
    patient_delay_weight = data.weights["patient_delay"]
    unscheduled_optional_weight = data.weights["unscheduled_optional"]
    #workload_weight = data.weights["nurse_eccessive_workload"]

    delay_coefficients = {
        (patient, day, room): day - patientset[patient].surgery_release_day
        for patient, day, room in PatientAdmission
    }

    age_coefficients = {(room, day, age1, age2): age2 - age1 for room, day, age1, age2 in AgeGap}

    # Construct the objective function
    objective = (
        mixed_age_weight * sum(age_coefficients[idx] * AgeGap[idx] for idx in AgeGap) +
        open_ot_weight * sum(FlowOTStart[idx] for idx in FlowOTStart) +
        patient_delay_weight * sum(delay_coefficients[idx] * PatientAdmission[idx]
                                    for idx in PatientAdmission) +
        unscheduled_optional_weight * UnscheduledVar)
        # + workload_weight * sum(workload_vars.values()))
    model.setObjective(objective, GRB.MINIMIZE)
    # Set the objective to minimize
    model.Params.TimeLimit = 120
    model.update()
    model.Params.Method = 3

    model.write(f"{output_dir}/model1.lp")
    # After building the model
    print(f"Number of variables: {model.numVars}")
    print(f"Number of constraints: {model.numConstrs}")
    model.Params.Threads = 4
    model.optimize()
    return {'model' : model, 'FlowOTStart' : FlowOTStart, 'FlowOTEnd' : FlowOTEnd, 'FlowSurgeon' : FlowSurgeon, 
        'PatientAdmission' : PatientAdmission, 'UnscheduledAmount' : UnscheduledVar.x}

def buildAssignmentSurgeon(FlowSurgeon, FlowOTEnd, sets):
    dayset = sets["days"]
    room_capacities = sets["room_capacities"]

    genderset = sets["genders"]
    agegroupset = sets["age_groups"]

    surgeonset = sets["surgeons"]
    otset = sets["operating_theaters"]

    modelFlow = Model("Flow")
    ots_by_day = {day : sorted([(otObj.availability[day], ot) for ot, otObj in otset.items() if otObj.availability[day] > 0]) for day in dayset}
    
    open_ots_by_day = defaultdict(list)
    for (day, u, v), var in FlowOTEnd.items():
        val = var.x
        for i in range(int(val + 0.5)):
            open_ots_by_day[day].append(ots_by_day[day][-1][1])
            del ots_by_day[day][-1]
        
    surgeries_by_day_surgeon = defaultdict(dict)
    for (surgeon, day, u, v), var in FlowSurgeon.items():
        if var.X > 0.5:
            if (v - u) not in surgeries_by_day_surgeon[(surgeon, day)]:
                surgeries_by_day_surgeon[(surgeon, day)][(v - u)] = 0
            surgeries_by_day_surgeon[(surgeon, day)][(v - u)] += 1
        
    Surgeon_day_size_ot_vars = {
        (surgeon, day, size, ot) : modelFlow.addVar(lb=0, vtype=GRB.INTEGER, name=f"Surgeon_day_size_ot_{surgeon}_{day}_{size}_{ot}")
        for day in dayset for surgeon in surgeonset for ot in open_ots_by_day[day] for size in surgeries_by_day_surgeon[surgeon, day]
    }

    vars_by_surgeon_size_day = defaultdict(list)
    vars_by_surgeon_day_ot = defaultdict(set)
    vars_by_ot_day = defaultdict(list)
    modelFlow.update()
    for (surgeon, day, size, ot), var in Surgeon_day_size_ot_vars.items():
        vars_by_surgeon_size_day[surgeon, day, size].append(var)
        vars_by_ot_day[ot, day].append((size, var))
        vars_by_surgeon_day_ot[surgeon, day, ot].add(var)

    Surgeon_day_ot_vars = {(surgeon, day, ot) : modelFlow.addVar(lb=0, vtype=GRB.BINARY, name=f"Surgeon_day_ot_{surgeon}_{day}_{ot}") for surgeon, day, ot in vars_by_surgeon_day_ot}

    for (surgeon, day, size, ot), var in Surgeon_day_size_ot_vars.items():
        modelFlow.addConstr(size * surgeries_by_day_surgeon[surgeon, day][size] * Surgeon_day_ot_vars[surgeon, day, ot] >= var, name=f"link_{surgeon}_{day}_{size}_{ot}")
    
    for (surgeon, day, size), varlist in vars_by_surgeon_size_day.items():
        modelFlow.addConstr(sum(varlist) == surgeries_by_day_surgeon[surgeon, day][size], name=f"demand_{surgeon}_{day}_{size}")

    for (ot, day), varlist in vars_by_ot_day.items():
        modelFlow.addConstr(sum(size * var for var, size in varlist) <= otset[ot].availability[day], name=f"cap_{ot}_{day}")

    modelFlow.setObjective(sum(Surgeon_day_ot_vars.values()), GRB.MINIMIZE)
    modelFlow.update()
    modelFlow.Params.TimeLimit = 30
    modelFlow.Params.Threads = 4
    modelFlow.optimize()
    return {'model' : modelFlow, 'Surgeon_day_size_ot_vars' : Surgeon_day_size_ot_vars, 'Surgeon_day_ot_vars' : Surgeon_day_ot_vars}

def buildSecond(PatientAdmission, sets, data):
    patientset = sets["patients"]
    #patientcopyset = sets["patient_copies"]
    roomset = sets["rooms"]
    dayset = sets["days"]
    patient_incompatible_rooms = sets["patient_incompatible_rooms"]
    room_capacities = sets["room_capacities"]
    genderset = sets["genders"]
    agegroupset = sets["age_groups"]

    PatientAdmission = {idx: var for idx, var in PatientAdmission.items() if var.x > 0.5}

    for patientObj in patientset.values():
        patientObj.assigned = False

    num_days = max(dayset) + 1
    for patient, day, room in PatientAdmission:
        patientObj = patientset[patient]
        patientObj.assigned = True
        patientObj.stay_range = [d for d in range(day, min(num_days, day + patientObj.length_of_stay))]
        patientObj.day = day

    for patientObj in patientset.values():
        if not patientObj.optinal:
            patientObj.stay_range = [d for d in range(0, 0 + patientObj.length_of_stay)]
            patientObj.day = 0

    patientset = {patient : patientObj for patient, patientObj in patientset.items() if patientObj.assigned}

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
        (patient, patientObj.day, room):
            model.addVar(lb=0, vtype=GRB.BINARY, name=f"PatientAdmission_{patient}_{patientObj.day}_{room}")
        for patient, patientObj in patientset.items() for room in rooms_by_patient[patient]
    }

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
                for day in patientset[patient].stay_range:
                    model.addConstr(
                        Gender[day, room, gender] >= PatientAdmission[patient, patientset[patient].day, room],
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
                    if patientset[patient].age_group != agegroup or day not in patientset[patient].stay_range:
                        continue

                    model.addConstr(
                        AgeGroup[room, day, agegroup] >= PatientAdmission[patient, patientset[patient].day, room],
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
        for day in patientset[patient].stay_range:
            patient_by_day_room_pr[(day, room)].add(var)

    # Room capacity constraint
    for (day, room), patient_set_cur in patient_by_day_room_pr.items():
        model.addConstr(
            sum(patient_set_cur) <= room_capacities[room],
            name=f"room_capacity_{room}",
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

    '''
    max_shift = (max(dayset) + 1) * 3
    max_worload_nurses = {shift : 0 for shift in range(max_shift)}
    nurseset = sets['nurses']

    for nurse in nurseset.values():
        for shift in nurse.working_shifts:
            max_worload_nurses[shift.id] = max(max_worload_nurses[shift.id], shift.max_load)

    workload_vars = {
        (room, shift) : model.addVar(lb=0, vtype=GRB.INTEGER, name=f"ShiftRoom_{room}_{shift}")
        for room in roomset
        for shift in max_worload_nurses
    }
    model.update()
    patient_admission_by_shift = defaultdict(set)
    for (patient, day, room), var in PatientAdmission.items():
        patientObj = patientcopyset[patient, day]
        for day in patientObj.stay_range:
            for shift in range(3 * day, 3 * (day + 1)):
                patient_admission_by_shift[room, shift].add((patientObj.workload_produced[shift], var))

    occupants_capacity = {(room, shift) : 0 for shift in range(max_shift) for room in roomset}
    for patientObj in patientset.values():
        if not patientObj.optinal:
            for day in patientObj.stay_range:
                for shift in range(3 * day, 3 * (day + 1)):
                    occupants_capacity[room, shift] += patientObj.workload_produced[shift]

    for (room, shift), var in workload_vars.items():
        model.addConstr(var + max_worload_nurses[shift] >= occupants_capacity[room, shift]  + sum(coef * var for coef, var in patient_admission_by_shift[room, shift]))
    '''
    delay_coefficients = {
        (patient, day, room): day - patientset[patient].surgery_release_day
        for patient, day, room in PatientAdmission
    }

    age_coefficients = {(room, day, age1, age2): age2 - age1 for room, day, age1, age2 in AgeGap}

    mixed_age_weight = data.weights["room_mixed_age"]
    patient_delay_weight = data.weights["patient_delay"]
    unscheduled_optional_weight = data.weights["unscheduled_optional"]
    #workload_weight = data.weights["nurse_eccessive_workload"]

    model.update()
    model.Params.Method = 3
    isBig = model.numVars > 5000
    
    if isBig:
        print("-----------------Big model")
        objective = (
            patient_delay_weight * sum(delay_coefficients[idx] * PatientAdmission[idx]
                                        for idx in PatientAdmission) +
            unscheduled_optional_weight * UnscheduledVar)
            #+ workload_weight * sum(workload_vars.values()))
            
        model.setObjective(objective, GRB.MINIMIZE)
        # Set the objective to minimize
        model.Params.TimeLimit = 90

        model.update()
        model.optimize()
        for var in Gender.values():
            var.lb = var.ub = round(var.x)

    objective = (
        mixed_age_weight * sum(age_coefficients[idx] * AgeGap[idx] for idx in AgeGap) +
        patient_delay_weight * sum(delay_coefficients[idx] * PatientAdmission[idx]
                                    for idx in PatientAdmission) +
        unscheduled_optional_weight * UnscheduledVar)
        # + workload_weight * sum(workload_vars.values()))

    model.setObjective(objective, GRB.MINIMIZE)
    # Set the objective to minimize
    model.Params.TimeLimit = round(120 - model.RunTime) if isBig else 120

    model.update()
    model.write(f"{output_dir}/model2.lp")
    model.Params.Threads = 4
    model.optimize()

    return {'model' : model, 'PatientAdmission' : PatientAdmission, 'AgeGroup' : AgeGroup, 'AgeGap' : AgeGap, 'Gender' : Gender,
            'UnscheduledAmount' : UnscheduledVar.x}

def buildThird(model, PatientAdmission, AgeGroup, AgeGap, Gender, sets, data):
    patientset = sets["patients"]
    patientcopyset = sets["patient_copies"]
    patientcopyppset = sets["patient_copies_per_patient"]
    roomset = sets["rooms"]
    dayset = sets["days"]
    nurseset = sets["nurses"]
    shiftset = sets["shifts"]

    vars_to_fix = [PatientAdmission, AgeGroup, AgeGap, Gender]

    for varlist in vars_to_fix:
        for var in varlist.values():
            if var.x < 0.5:
                model.remove(var)
            else:
                assert var.x < 1.5
                var.ub = var.lb = 1.0

    PatientAdmission = {idx: var for idx, var in PatientAdmission.items() if var.x > 0.5}
    AgeGroup = {idx: var for idx, var in AgeGroup.items() if var.x > 0.5}
    AgeGap = {idx: var for idx, var in AgeGap.items() if var.x > 0.5}
    Gender = {idx: var for idx, var in Gender.items() if var.x > 0.5}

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
        for day in patientset[patient].stay_range:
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
            assert shift//3 in patientset[patient].stay_range
            model.addConstr(NurseToPatientShift[nurse, patient, day,
                                                shift] >= NurseToRoom[nurse, room, shift] +
                            PatientAdmission[patient, day, room] - 1,
                            name=f"NurseToPatientShift_{nurse}_{room}_{shift}_{patient}_{day}")
            '''
            model.addConstr(NurseToRoom[nurse, room,
                                        shift] >= NurseToPatientShift[nurse, patient, day, shift] +
                            PatientAdmission[patient, day, room] - 1,
                            name=f"NurseToPatientRoomShift_{nurse}_{room}_{shift}_{patient}_{day}")'''

    # Set the objective to minimize
    #model.Params.TimeLimit = 590 - round(timer() - start)
    model.Params.TimeLimit = 480 - round(timer() - start)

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

    model.write(f"{output_dir}/model3.lp")

    # Optimize the model
    model.Params.Threads = 4
    model.optimize()
    return {'model' : model, 'PatientAdmission' : PatientAdmission, 'AgeGroup' : AgeGroup, 'AgeGap' : AgeGap, 
        'MinSkillSlack' : MinSkillSlack, 'MaxNumNurse' : MaxNumNurse, 'MaxWorkloadSlack' : MaxWorkloadSlack , 'NurseToRoom' : NurseToRoom,
        'Gender' : Gender, 'NurseToPatientShift': NurseToPatientShift}

def buildFourth(modelThree, PatientAdmissionPrev, GenderPrev, NurseToPatientShiftPrev, NurseToRoomPrev, sets, data):
    patientset = sets["patients"]
    patientcopyset = sets["patient_copies"]
    patientcopyppset = sets["patient_copies_per_patient"]
    roomset = sets["rooms"]
    dayset = sets["days"]
    patient_incompatible_rooms = sets["patient_incompatible_rooms"]
    room_capacities = sets["room_capacities"]
    genderset = sets["genders"]
    agegroupset = sets["age_groups"]
    nurseset = sets["nurses"]
    shiftset = sets["shifts"]

    patientset = {patient : patientObj for patient, patientObj in patientset.items() if patientObj.assigned}
    gender_by_room = {(day, room) : gender for day, room, gender in GenderPrev}

    model = Model("PatientAssignment")

    rooms_by_patient = {
    patient: {
        room for room in roomset if (patient, room) not in patient_incompatible_rooms and
        (patientObj.optinal or patientObj.room_id == room) and 
        sum(1 if gender_by_room[day, room] == patientObj.gender else 0 for day in patientObj.stay_range) == len(patientObj.stay_range)
        } for patient, patientObj in patientset.items()
    }

    patients_by_room = {
        room: {
            patient
            for patient, patientObj in patientset.items()
            if (patient, room) not in patient_incompatible_rooms and
            (patientObj.optinal or patientObj.room_id == room) and
            all(gender_by_room[day, room] == patientObj.gender for day in patientObj.stay_range)
        } for room in roomset
    }

    PatientAdmission = {
        (patient, patientObj.day, room):
            model.addVar(lb=0, vtype=GRB.BINARY, name=f"PatientAdmission_{patient}_{patientObj.day}_{room}")
        for patient, patientObj in patientset.items() for room in rooms_by_patient[patient]
    }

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

    # Constraint: AgeGroup >= RoomVar
    for agegroup in agegroupset:
        for room in roomset:
            for day in dayset:
                for patient in patients_by_room[room]:
                    if patientset[patient].age_group != agegroup or day not in patientset[patient].stay_range:
                        continue

                    model.addConstr(
                        AgeGroup[room, day, agegroup] >= PatientAdmission[patient, patientset[patient].day, room],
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
        for day in patientset[patient].stay_range:
            patient_by_day_room_pr[(day, room)].add(var)

    # Room capacity constraint
    for (day, room), patient_set_cur in patient_by_day_room_pr.items():
        model.addConstr(
            sum(patient_set_cur) <= room_capacities[room],
            name=f"room_capacity_{room}",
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

    patientcopyset = {
        (patient, day): patientcopyset[patient, day] for patient, day, room in PatientAdmission
    }

    room_by_nurse_previously = defaultdict(set)
    for (nurse, room, shift), var in NurseToRoomPrev.items():
        if var.x > 0.5:
            room_by_nurse_previously[nurse, shift].add(room)

    NurseToPatientShift = {
        (nurse, patient, day, shift.id):
            model.addVar(lb=0,
                         vtype=GRB.BINARY,
                         name=f"NurseToPatientShift_{nurse}_{patient}_{day}_{shift.id}")
        for nurse in nurseset
        for shift in nurseset[nurse].working_shifts
        for (patient, day), patientCopy in patientcopyset.items()
        if shift.day in patientCopy.stay_range 
    }
    #and any((patient, day, room) in PatientAdmission for room in room_by_nurse_previously[nurse, shift.day]) 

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
                if (patient, day_p, shift) not in MinSkillSlack:
                    [(nurse, room2, day2) for (nurse, room2, day2), var in NurseToRoomPrev.items() if var.x > 0.5 and room == room2 and day2 == day]
                    breakpoint()
                assert (patient, day_p, shift) in MinSkillSlack

    MaxNumNurse = model.addVars(patientset, lb=0, vtype=GRB.INTEGER, name="MaxNumNurse")

    MaxWorkloadSlack = {
        (nurse, shift.id):
            model.addVar(lb=0, vtype=GRB.CONTINUOUS, name=f"MaxWorkloadSlack_{nurse}_{shift.id}")
        for nurse in nurseset for shift in nurseset[nurse].working_shifts
    }

    NurseToRoom = {
        (nurse, room, shift):
            model.addVar(lb=0, vtype=GRB.BINARY, name=f"NurseToRoom_{nurse}_{room}_{shift}")
        for nurse, room, shift in NurseToRoomPrev
    }

    '''NurseToRoom = {
        (nurse, room, shift.id):
            model.addVar(lb=0, vtype=GRB.BINARY, name=f"NurseToRoom_{nurse}_{room}_{shift.id}")
        for nurse in nurseset for room in roomset for shift in nurseset[nurse].working_shifts
    }'''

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
    for patient in patientset:
        model.addConstr(
            sum(NurseToPatient[nurse, patientday[0], patientday[1]]
                for patientday in patientcopyppset[patient]
                for nurse in nurses_by_patientday_indices[patientday]) <= MaxNumNurse[patient],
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
        for day in patientset[patient].stay_range:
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
            assert shift//3 in patientset[patient].stay_range
            model.addConstr(NurseToPatientShift[nurse, patient, day,
                                                shift] >= NurseToRoom[nurse, room, shift] +
                            PatientAdmission[patient, day, room] - 1,
                            name=f"NurseToPatientShift_{nurse}_{room}_{shift}_{patient}_{day}")


    nurse_skill_weight = data.weights["room_nurse_skill"]
    continuity_weight = data.weights["continuity_of_care"]
    workload_weight = data.weights["nurse_eccessive_workload"]
    mixed_age_weight = data.weights["room_mixed_age"]
    patient_delay_weight = data.weights["patient_delay"]
    unscheduled_optional_weight = data.weights["unscheduled_optional"]
    

    delay_coefficients = {
        (patient, day, room): day - patientset[patient].surgery_release_day
        for patient, day, room in PatientAdmission
    }

    age_coefficients = {(room, day, age1, age2): age2 - age1 for room, day, age1, age2 in AgeGap}
    model.Params.Method = 3

    model.update()
    objective = (
        mixed_age_weight * sum(age_coefficients[idx] * AgeGap[idx] for idx in AgeGap) +
        patient_delay_weight * sum(delay_coefficients[idx] * PatientAdmission[idx]
                                    for idx in PatientAdmission) +
        unscheduled_optional_weight * UnscheduledVar +
        nurse_skill_weight * sum(MinSkillSlack[idx] for idx in MinSkillSlack) +
        continuity_weight * sum(MaxNumNurse[idx] for idx in MaxNumNurse) +
        workload_weight * sum(MaxWorkloadSlack[idx] for idx in MaxWorkloadSlack))

    for idx, var in PatientAdmissionPrev.items():
        PatientAdmission[idx].start = var.x

    for idx, var in NurseToPatientShiftPrev.items():
        NurseToPatientShift[idx].start = var.x

    for idx, var in NurseToRoomPrev.items():
        NurseToRoom[idx].start = var.x
    
    for (nurse, room, shift), var in NurseToRoomPrev.items():
        NurseToRoom[nurse, room, shift].lb = NurseToRoom[nurse, room, shift].ub = round(var.x)

    model.setObjective(objective, GRB.MINIMIZE)
    # Set the objective to minimize
    model.Params.TimeLimit = 600 - round(timer() - start) - 10
    model.Params.Threads = 4
    model.optimize()

    if 600 - round(timer() - start) - 10 > 30:
        for (nurse, room, shift), var in NurseToRoom.items():
            NurseToRoom[nurse, room, shift].lb = 0
            NurseToRoom[nurse, room, shift].ub = 1

        for var in PatientAdmission.values():
            var.lb = var.ub = round(var.x)
        
        model.Params.TimeLimit = 600 - round(timer() - start) - 10
        model.update()
        model.Params.Threads = 4
        model.optimize()

    return {'model' : model, 'PatientAdmission' : PatientAdmission, 'AgeGroup' : AgeGroup, 'AgeGap' : AgeGap, 
        'MinSkillSlack' : MinSkillSlack, 'MaxNumNurse' : MaxNumNurse, 'MaxWorkloadSlack' : MaxWorkloadSlack , 'NurseToRoom' : NurseToRoom,
        'Gender' : GenderPrev, 'UnscheduledAmount' : UnscheduledVar.x, 'NurseToPatientShift': NurseToPatientShift}

def buildPatientToOT(PatientAdmission, Surgeon_day_size_ot_vars, sets):
    patientset = copy.deepcopy(sets["patients"])

    # Criar o modelBipo
    modelBip = Model("BipartiteMatching")
    # Conjuntos de vértices
    patient_vertices = []
    surgeon_vertices = []

    for (surgeon, day, size, ot), var in Surgeon_day_size_ot_vars.items():
        val = int(var.x + 0.5)
        for i in range(val):
            surgeon_vertices.append((surgeon, day, size, ot))

    for (patient, day, room), var in PatientAdmission.items():
        if var.x > 0.5 and patientset[patient].optinal:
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
            if x[i, j].x > 0.5:
                patient_ot_sol[patient_vertices[j][0]] = surgeon_vertices[i][-1]

    return {'model' : modelBip, 'patient_ot_sol' : patient_ot_sol}

def printOutput(model, PatientAdmission, AgeGroup, AgeGap, MinSkillSlack, MaxNumNurse, MaxWorkloadSlack, FlowOTStart, Surgeon_day_ot_vars,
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

    surgeon_map_by_day = {}
    for (surgeon, day, ot), var in Surgeon_day_ot_vars.items():
        if var.X > 0.5:
            if (surgeon, day) not in surgeon_map_by_day:
                surgeon_map_by_day[(surgeon, day)] = 0
            else:
                surgeon_map_by_day[(surgeon, day)] += 1

    data.append((
        "SurgeonTransfer", surgeon_transfer_weight, sum(val for val in surgeon_map_by_day.values()),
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


def three_stage(data, sets):
       
    modelFirst = buildFirst(data, sets, output_dir)
    
    modelFlow = buildAssignmentSurgeon(modelFirst['FlowSurgeon'], modelFirst['FlowOTEnd'], sets)
    
    modelSecond = buildSecond(modelFirst['PatientAdmission'], sets, data)
    
    modelThird = buildThird(modelSecond['model'], modelSecond['PatientAdmission'], modelSecond['AgeGroup'], modelSecond['AgeGap'],
        modelSecond['Gender'], sets, data)

    #modelFourth = buildFourth(modelThird['model'], modelThird['PatientAdmission'], modelThird['Gender'], modelThird['NurseToPatientShift'], modelThird['NurseToRoom'], sets, data)
    #modelFourth = buildFourth(modelFourth['model'], modelFourth['PatientAdmission'], modelFourth['Gender'], modelFourth['NurseToPatientShift'], modelFourth['NurseToRoom'], sets, data)
    
    modelPatientOT = buildPatientToOT(modelThird['PatientAdmission'], modelFlow['Surgeon_day_size_ot_vars'], sets)

    printOutput(modelThird['model'], modelThird['PatientAdmission'], modelThird['AgeGroup'], modelThird['AgeGap'], 
        modelThird['MinSkillSlack'], modelThird['MaxNumNurse'], modelThird["MaxWorkloadSlack"], modelFirst["FlowOTStart"], 
        modelFlow['Surgeon_day_ot_vars'], modelFirst["UnscheduledAmount"] + modelSecond["UnscheduledAmount"], modelPatientOT['patient_ot_sol'], sets, data)


def main(inst, output_dir):
    data = parser(inst)
    sets = extract_sets(data)
    three_stage(data, sets)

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
