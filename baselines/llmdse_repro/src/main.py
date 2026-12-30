from config import *
from util import *
from explorer import *
from concurrent.futures import ThreadPoolExecutor

def llm_dse(c_code):
    designs = [(None, get_default_design(CONFIG_FILE))]
    explorer = Explorer(c_code, get_default_design(CONFIG_FILE).keys())
    # [FORGE-repro] Convergence stop: stop when explore() returns empty for 2 consecutive rounds (reachable space exhausted).
    #   The released code has no such check → on small kernels, once PIPE combinations are exhausted and the TILE branch
    #   (which only accepts util>80% parents, never triggered on small kernels) has nothing, it spins idle burning LLM calls
    #   until 500 iterations/8 h (doitgen observed 6 idle rounds).
    #   This only terminates idle spinning; no search/evaluation behavior changes (empty rounds produce no evaluations anyway).
    empty_rounds = 0
    while explorer.proceed():
        compile_args = [(WORK_DIR, explorer.c_code, design, explorer.i_steps + i) for i, (_, design) in enumerate(designs)]
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            merlin_results = list(executor.map(lambda args: eval_design(*args), compile_args))
        for i, merlin_result in enumerate(merlin_results):
            prev_design, design = designs[i]
            prev_hls_results, prev_hls_warnings = explorer.load_results(prev_design)
            curr_hls_results, curr_hls_warnings = merlin_result
            reflection = explorer.self_reflection(prev_design, design, prev_hls_results, prev_hls_warnings, curr_hls_results, curr_hls_warnings, explorer.get_index(prev_design), explorer.i_steps)
            pragma_warnings = explorer.analyze_warnings(curr_hls_warnings)
            explorer.record_history(design, curr_hls_results, pragma_warnings, reflection)
        designs = [(design, {**design, pragma_name: pragma_value}) for design, pragma_name, pragma_value in explorer.explore()]
        # [FORGE-repro] see above: consecutive empty rounds = convergence
        empty_rounds = empty_rounds + 1 if not designs else 0
        if empty_rounds >= 2:
            print("[FORGE-repro] no new design proposals for 2 consecutive rounds (reachable space exhausted), stopping on convergence")
            break

if __name__ == "__main__":
    print_config()
    c_code = open(C_CODE_FILE, "r").read()
    llm_dse(c_code)
