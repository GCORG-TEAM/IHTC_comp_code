DIRS=("ihtc2024_final_instances" "ihtc2024_test_dataset" "ihtc2024_competition_instances")
TYPE=("final" "test" "competition")

NPROC=6   # maximum number of parallel solver jobs

for i in ${!DIRS[@]}; do
    dir=${DIRS[$i]}
    type=${TYPE[$i]}

    # Collect all JSON files
    files=(../datasets/$dir/*.json)

    printf "%s\n" "${files[@]}" | xargs -I{} -P$NPROC bash -c '
        file="{}"
        inst=$(basename "$file" .json)
        outdir=../results/'${type}'_instances/${inst}_output
        mkdir -p "$outdir"
        echo -e "\nStarting to solve $inst"
        python3 solver/BigModel/model1.py "$file" > "$outdir/solver.log" 2>&1
        echo -e "Finished solving $inst\n"
    '
done
