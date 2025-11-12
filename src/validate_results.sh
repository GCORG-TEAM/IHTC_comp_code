TYPE=("test" "competition" "final")
TYPE_NAME=("dataset" "instances" "instances")

for i in ${!TYPE[@]}; do
    COUNTER_NO_SOLUTION=0
    COUNTER_SOLUTIONS=0
    insts_not_solved=()
    for folder in ../results/${TYPE[$i]}_instances/*; do
        inst=$(basename $folder)
        inst_name=$(echo $inst | cut -d'_' -f1)
        if [ -f $folder/out.json ]; then
            COUNTER_SOLUTIONS=$((COUNTER_SOLUTIONS+1))
            ./validator/IHTP_Validator ../datasets/ihtc2024_${TYPE[$i]}_${TYPE_NAME[$i]}/$inst_name.json $folder/out.json > $folder/validator.log
        else
            COUNTER_NO_SOLUTION=$((COUNTER_NO_SOLUTION+1))
            insts_not_solved+=($inst)
            echo "Output file for $inst does not exist -- Solver might have not found a solution within the time limit..." > $folder/validator.log
        fi
    done
    echo "Number of ${TYPE[$i]}-instances with solutions: $COUNTER_SOLUTIONS"
    echo "Number of ${TYPE[$i]}-instances without solutions: $COUNTER_NO_SOLUTION"
    for inst in ${insts_not_solved[@]}; do
        echo "-> $inst not solved"
    done
    echo ""
done