from base import *

from base import *
from timeit import default_timer as timer

def main(inst, output_dir):
    data = parser(inst)
    sets = extract_sets(data)
    import multiSolver
    multiSolver.multiSolver(data, sets, output_dir, timer, start)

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
