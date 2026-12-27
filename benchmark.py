"""Runtime figures for the CTL agent (PureLogicAI). Run from the PyFindMe folder.
Set the ViTAMiN key in the VITAMIN_API_KEY environment variable."""
import contextlib, io, os, random, statistics, time
import vitamin_client
from ai_behavior_tree import BehaviorTreeAI
from ai_logic import PureLogicAI
from CTL_bridge import UserPredictor
from pyFighters import Action, LogicFightersState

CLASSES = ["Warrior", "Mage", "Ranger"]
TARGET = 20          # successful planning steps per pass
MAX_MATCHES = 60

rate_limited = False
_sleep = time.sleep
def _tracking_sleep(seconds):
    global rate_limited
    rate_limited = True      # the client only sleeps on HTTP 429
    _sleep(seconds)
vitamin_client.time.sleep = _tracking_sleep


def dag_size(root):
    seen, stack = set(), [root]
    while stack:
        node = stack.pop()
        if node not in seen:
            seen.add(node)
            stack.extend(child for *_, child in node.transitions)
    return len(seen)


def run(client):
    """Same seed in both passes, so the second one replays the same states."""
    global rate_limited
    random.seed(0)
    bt = BehaviorTreeAI()
    times, sizes = [], {2: [], 3: []}
    for match in range(MAX_MATCHES):
        state = LogicFightersState(CLASSES[match % 3], CLASSES[(match // 3) % 3])
        predictor = UserPredictor()    # reset at every match, as in the game
        ai = PureLogicAI(client, predictor)
        last_p = last_n = None
        for _ in range(30):
            if state.is_finished() or len(times) >= TARGET:
                break
            player_move = bt.decide_action(state, npc_role="player")
            rate_limited = False
            start = time.perf_counter()
            ai._async_compute(state, last_p, last_n)
            elapsed = (time.perf_counter() - start) * 1000
            if ai.last_formula != "fallback":
                if not rate_limited:
                    times.append(elapsed)
                low = any(f.hp / f.stats["max_hp"] <= 0.5 for f in (state.player, state.npc))
                sizes[3 if low else 2].append(dag_size(ai.horizon_tree))
            npc_move = ai.current_plan[0]["npc_action"] if ai.current_plan else Action.DEFEND
            predictor.record_action(state.player, player_move)
            state.apply_action_resolution(player_move, npc_move)
            last_p, last_n = player_move, npc_move
        ai.shutdown()
        if len(times) >= TARGET:
            break
    return times, sizes


if __name__ == "__main__":
    client = vitamin_client.VitaminClient(api_key= os.environ.get("VITAMIN_API_KEY"))
    client.cache = {}                   # first pass: everything is a cache miss
    client.save_cache = lambda: None    # leave the cache on disk untouched
    with contextlib.redirect_stdout(io.StringIO()):
        miss, sizes = run(client)
        calls = client.api_calls
        hit, _ = run(client)
    if len(miss) < 2 or len(hit) < 2:
        raise SystemExit("Too few successful steps: check the API key and the connection.")
    print(f"API calls: first pass {calls}, second pass {client.api_calls - calls} (should be 0)")
    macro = lambda name, value: print(f"\\newcommand{{\\{name}}}{{{value}}}")
    fmt = lambda xs: f"${statistics.mean(xs):.1f} \\pm {statistics.stdev(xs):.1f}$"
    for name, depth in (("nodesDtwo", 2), ("nodesDthree", 3)):
        macro(name, f"{statistics.mean(sizes[depth]):.1f}" if sizes[depth] else "??")
    macro("latMiss", fmt(miss))
    macro("latHit", fmt(hit))
    macro("nMiss", len(miss))
    macro("nHit", len(hit))