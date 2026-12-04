import os
import io
import sys
import time
import torch
import concurrent.futures
from collections import Counter

from pyFighters import Action, LogicFightersState
from CTL_bridge import UserPredictor
from vitamin_client import VitaminClient
from neuro_symbolic_env import CTLVocabulary, GrammarMasker
from ai_neuro_symbolic import NeuroSymbolicAI
from ai_logic import PureLogicAI
from ai_behavior_tree import BehaviorTreeAI

ATOMIC_PROPS = [
    "Dead_P", "CanKill_N", "LowHP_P", "HP_Advantage_N", 
    "SpecialReady_N", "Fortified_N", "Threat_P", "CounterReady_N", "Horizon"
]

CLASSES = ["Warrior", "Mage", "Ranger"]

# Variabili globali per i worker paralleli
w_vocab = None
w_masker = None
w_vitamin = None
w_bt = None
w_agents = {}


def safe_load(path):
    with open(path, "rb") as f:
        return torch.load(io.BytesIO(f.read()), map_location="cpu")


def init_eval_worker():
    """Inizializza un worker parallelo caricando la cache una sola volta in RAM."""
    global w_vocab, w_masker, w_vitamin, w_bt, w_agents
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
    
    w_vocab = CTLVocabulary(ATOMIC_PROPS)
    w_masker = GrammarMasker(w_vocab)
    w_vitamin = VitaminClient(api_key="821b5bd238df54433364778326920866cca018890e4b4ccc2391853eefedc56e")
    w_bt = BehaviorTreeAI()
    w_agents = {}


def run_single_eval_match(args):
    """Esegue una singola partita di benchmark in un worker parallelo."""
    global w_vocab, w_masker, w_vitamin, w_bt, w_agents
    mode, state_dict, p_cls, n_cls, max_turns = args

    if mode not in w_agents:
        if mode == "PURE_LOGIC":
            w_agents[mode] = PureLogicAI(w_vitamin, UserPredictor())
        else:
            ag = NeuroSymbolicAI(w_vitamin, UserPredictor(), w_vocab, w_masker, ablation_mode=mode)
            if state_dict is not None:
                ag.policy_net.load_state_dict(state_dict, strict=False)
            ag.policy_net.eval()
            w_agents[mode] = ag

    agent = w_agents[mode]
    agent.user_predictor = UserPredictor()
    agent.current_plan = []
    
    state = LogicFightersState(p_cls, n_cls)
    state.player.char_class = p_cls
    state.npc.char_class = n_cls

    turns = 0
    mc_calls = 0
    rejected = 0
    formulas_used = []
    last_p, last_n = None, None
    
    # Tracciamo solo le nuove entry aggiunte in questo match per non serializzare 20MB di cache ogni volta
    keys_before = set(w_vitamin.cache.keys())

    while not state.is_finished() and turns < max_turns:
        turns += 1
        enemy_act = w_bt.decide_action(state, npc_role="player")
        my_act = None

        if mode == "FIXED_TIMING":
            agent.current_plan = []

        if agent.current_plan:
            step = agent.current_plan[0]
            if step.get("expected_player_action", enemy_act) == enemy_act:
                my_act = agent.current_plan.pop(0)["npc_action"]
            else:
                agent.current_plan = []

        if my_act is None:
            if mode == "PURE_LOGIC":
                c_before = len(w_vitamin.cache)
                agent._async_compute(state, last_p, last_n)
                mc_calls += max(1, len(w_vitamin.cache) - c_before)
                f_str = getattr(agent, "last_formula", None)
                if f_str and "fallback" not in f_str:
                    formulas_used.append(f_str)
                else:
                    rejected += 1
                if agent.current_plan:
                    my_act = agent.current_plan.pop(0)["npc_action"]
                else:
                    my_act = Action.DEFEND
            else:
                agent.excluded_portfolio_indices.clear()
                for _ in range(3):
                    mc_calls += 1
                    status = agent._async_compute(state, last_p, last_n)
                    form = getattr(agent, "last_formula", "")
                    if status == "SUCCESS" and agent.current_plan:
                        formulas_used.append(form)
                        my_act = agent.current_plan.pop(0)["npc_action"]
                        break
                    else:
                        rejected += 1
                if my_act is None:
                    my_act = Action.DEFEND

        agent.user_predictor.record_action(state.player, enemy_act)
        state.apply_action_resolution(enemy_act, my_act)
        last_p, last_n = enemy_act, my_act

    win = 1 if (state.is_finished() and state.npc.hp > 0 and state.player.hp <= 0) else 0
    new_cache_entries = {k: w_vitamin.cache[k] for k in (set(w_vitamin.cache.keys()) - keys_before)}

    return (win, n_cls, turns, mc_calls, rejected, formulas_used, new_cache_entries)


def evaluate_model_parallel(executor, agent_name, mode, weight_path, main_vitamin, matches_per_pair=10, max_turns=35):
    state_dict = None
    if mode != "PURE_LOGIC":
        if os.path.exists(weight_path):
            state_dict = safe_load(weight_path)
        else:
            print(f"⚠️ File '{weight_path}' non trovato per {agent_name}! Salto.")
            return None

    tasks = []
    for p_cls in CLASSES:
        for n_cls in CLASSES:
            for _ in range(matches_per_pair):
                tasks.append((mode, state_dict, p_cls, n_cls, max_turns))

    total_games = len(tasks)
    wins = 0
    total_turns = 0
    total_mc_calls = 0
    total_rejected = 0
    formula_counter = Counter()
    class_wins = {c: 0 for c in CLASSES}
    class_totals = {c: 0 for c in CLASSES}

    start_t = time.time()
    futures = [executor.submit(run_single_eval_match, t) for t in tasks]
    completed = 0
    new_http = 0

    for fut in concurrent.futures.as_completed(futures):
        win, n_cls, turns, mc_calls, rej, forms, new_cache = fut.result()
        completed += 1
        wins += win
        class_wins[n_cls] += win
        class_totals[n_cls] += 1
        total_turns += turns
        total_mc_calls += mc_calls
        total_rejected += rej
        formula_counter.update(forms)
        
        if new_cache:
            new_http += len(new_cache)
            main_vitamin.cache.update(new_cache)
            main_vitamin.unsaved_changes += len(new_cache)

        elapsed = time.time() - start_t
        curr_wr = (wins / completed) * 100
        sys.stdout.write(
            f"\r   ⚡ [{agent_name:<26}] {completed:>2}/{total_games} match | "
            f"WR: {curr_wr:>5.1f}% | MC Calls: {total_mc_calls:>4} (Nuove HTTP: {new_http:>3}) | {elapsed:>4.1f}s   "
        )
        sys.stdout.flush()

    if main_vitamin.unsaved_changes > 0:
        main_vitamin.save_cache()

    wr = (wins / total_games) * 100
    rej_rate = (total_rejected / max(1, total_mc_calls)) * 100
    calls_per_game = total_mc_calls / total_games
    avg_t = total_turns / total_games
    compound_pct = sum(v for k, v in formula_counter.items() if " and " in k or " or " in k) / max(1, sum(formula_counter.values())) * 100

    print(f"\r   ✅ [{agent_name:<26}] Finito in {time.time() - start_t:.1f}s | WR: {wr:.1f}% ({wins}/{total_games}) | Turni: {avg_t:.1f}{' '*25}")

    return {
        "name": agent_name,
        "wr": wr,
        "avg_turns": avg_t,
        "calls_per_game": calls_per_game,
        "rej_rate": rej_rate,
        "compound_pct": compound_pct,
        "class_wr": {c: (class_wins[c] / class_totals[c]) * 100 for c in CLASSES},
        "top_formulas": formula_counter.most_common(3)
    }


if __name__ == "__main__":
    main_vitamin = VitaminClient()
    max_workers = max(4, (os.cpu_count() or 8) - 2)

    configs = [
        ("NeuroSymbolic FULL", "FULL", "neuro_symbolic_full_best.pth"),
        ("Ablation 1: Fixed Formulas", "FIXED_FORMULAS", "neuro_symbolic_fixed_formulas_best.pth"),
        ("Ablation 2: Fixed Timing", "FIXED_TIMING", "neuro_symbolic_fixed_timing_best.pth"),
        ("PureLogicAI (Baseline)", "PURE_LOGIC", ""),
    ]

    print(f"🚀 Avvio Benchmark Parallelo su {max_workers} Core (90 match bilanciati per modello)\n")

    results = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers, initializer=init_eval_worker) as executor:
        for name, mode, path in configs:
            res = evaluate_model_parallel(executor, name, mode, path, main_vitamin, matches_per_pair=10)
            if res:
                results.append(res)

    print("\n" + "=" * 105)
    print(f"{'MODELLO':<28} | {'WIN RATE':<9} | {'TURNI':<6} | {'MC CALLS/MATCH':<14} | {'REJECT %':<9} | {'COMPOUND %':<10}")
    print("-" * 105)
    for r in results:
        print(f"{r['name']:<28} | {r['wr']:>6.1f}%  | {r['avg_turns']:>5.1f}  | {r['calls_per_game']:>12.1f}  | {r['rej_rate']:>7.1f}%  | {r['compound_pct']:>8.1f}%")
    print("=" * 105)

    for r in results:
        c_str = " | ".join([f"{c}: {r['class_wr'][c]:.1f}%" for c in CLASSES])
        f_str = ", ".join([f"'{k}' ({v})" for k, v in r['top_formulas']])
        print(f"🔹 {r['name']} -> Class WR [{c_str}]")
        print(f"   Top Formule: {f_str}\n")