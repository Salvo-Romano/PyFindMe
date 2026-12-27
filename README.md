<div align="center">

# PyFindMe

**Live CTL Model Checking with Context-Aware Player Modeling**

[![AAMAS 2027](https://img.shields.io/badge/AAMAS_2027-Demo_Submission-blue)](https://github.com/Salvo-Romano/PyFindMe)
[![Python 3](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Pygame](https://img.shields.io/badge/Frontend-Pygame-green)](https://www.pygame.org/)
[![Demo Video](https://img.shields.io/badge/YouTube-Demo_Video-FF0000?logo=youtube&logoColor=white)](https://youtu.be/9utymNhCA1o)

*Salvatore Romano (University of Naples Federico II) · Vadim Malvone (Télécom Paris) · Aniello Murano (University of Naples Federico II)*

[Watch the Demo Video](https://youtu.be/9utymNhCA1o) · [Installation](#installation--usage) · [Architecture](#architecture) · [Citation](#citation)

</div>

---

## Overview

**PyFindMe** is a lightweight, engine-independent Python evolution of the *FindMe* framework that decouples runtime formal verification from Unreal Engine 5. At each planning step, the agent predicts likely opponent actions using a context-aware player model, builds a bounded Kripke model from the current state, verifies prioritized **Computation Tree Logic (CTL)** goals through the **ViTAMiN** model checker, and extracts multi-step plans via **Expectimax**.

The framework ships with **LogicFighters**, a 2D turn-based tactical fighting game built with Pygame where users can play against either **PyFindMe** (`Pure Logic` in the setup screen) or a scripted **Behavior Tree** baseline while inspecting verified goals, predicted move probabilities, and the underlying Kripke DAG in real time.

> **Note on CTL semantics:** Because edges combine both players' actions, an existential CTL goal certifies *reachability* within the bounded, pruned Kripke model rather than strict enforceability. The player model separates likely continuations from unlikely ones.

---

## Architecture

```mermaid
flowchart LR
    S["Game State sₜ"] --> P["UserPredictor"]
    P -->|"move probabilities"| D["Kripke Horizon DAG"]
    D -->|"model M, goals φᵢ"| V["ViTAMiN Model Checker"]
    V -->|"satisfying states"| E["Expectimax Plan Extractor"]
    E -.->|"re-plan on divergence"| S
```

1. **Context-Aware Player Model (`UserPredictor`):** Tracks separate move counts across three tactical contexts (special attack ready, low HP at or below 35%, and neutral states). Each context starts from a domain-informed prior, updates after every turn, and resets at the start of each new match. The predictor is queried at every simulated node in the lookahead, excludes unavailable moves, and discounts immediate repetitions.
2. **Online Kripke Model (`CTL_bridge`):** Expands a bounded DAG of depth 2 from the current state (automatically extending to depth 3 once either fighter drops to 50% HP or below), pruning low-probability player replies. States sharing depth, cooldown status, atomic propositions, and abstracted HP, SP, and buff values are merged, with self-loops on leaf nodes ensuring a total transition relation.
3. **Prioritized CTL Verification (`vitamin_client`):** Submits the four tactical goals below to the ViTAMiN web API in a single batch request, backed by a persistent local disk cache (`vitamin_cache.json`).
4. **Expectimax Plan Extraction (`ai_logic`):** For the highest-priority satisfied goal, filters NPC moves whose successor under the player's most probable reply still satisfies the goal, then selects the admissible action maximizing expected utility across all predicted replies. Plans are discarded and recomputed whenever the observed abstract state diverges from the predicted one, defaulting to `DEFEND` if no goal yields a plan.

### Verified CTL Goals

| Priority | Intent | CTL Formula |
| :---: | :--- | :--- |
| 1 | **Finish** | `E(Alive_N U Dead_P)` |
| 2 | **Pressure** | `E(Alive_N U (Horizon and LowHP_P))` |
| 3 | **Prepare** | `E(Alive_N U (Horizon and SpecialReady_N and HP_Advantage_N))` |
| 4 | **Survive** | `E(Alive_N U Horizon)` |

---

## LogicFighters Testbed

In **LogicFighters**, players choose among three asymmetric classes and simultaneously select one of five actions each turn:

* **Classes:**
  * **Warrior** — High HP and a defensive buff (*Fortify*).
  * **Mage** — SP-charging buff (*Focus*) and a high-burst special attack.
  * **Ranger** — Offensive damage buff (*Sharpen*) and projectile attacks.
* **Actions:** `ATTACK`, `DEFEND` (halves incoming damage), `BREAK` (guard-breaker with a one-turn cooldown), `BUFF`, and `SPECIAL` (unlocked by charging SP through attacking and blocking).
* **Opponents:** `PURE LOGIC` (PyFindMe CTL agent) or `BEHAVIOR TREE` (class-specific priority rules with occasional random deviations).

### Controls & Live Inspection

| Input | Action |
| :--- | :--- |
| `Mouse Click` | Select your class, opponent AI, or turn action |
| `SPACE` | Resolve the current turn |
| `T` / `INSPECT TREE [T]` | Open or close the interactive **TreeViewer** (DAG & atomic propositions) |
| `E` | Export the current Kripke model to `model.txt` for external verification |
| Side panel arrow tab | Toggle the **FindMe Engine** panel (goal, predictions, plan, DAG & cache stats) |
| `ESC` | Close the TreeViewer overlay or toggle the pause menu |

---

## Installation & Usage

No dedicated GPU is required; the demo runs entirely on CPU.

### 1. Clone and install dependencies

```bash
git clone [https://github.com/Salvo-Romano/PyFindMe.git](https://github.com/Salvo-Romano/PyFindMe.git)
cd PyFindMe
pip install -r requirements.txt
```

`requirements.txt` contains only lightweight dependencies (`pygame` and `requests`).

### 2. Configure the ViTAMiN API key

To query the remote ViTAMiN model checker for unseen states, set the `VITAMIN_API_KEY` environment variable (do not hardcode it in source files):

```powershell
# Windows PowerShell (permanent; restart your terminal/IDE afterwards)
setx VITAMIN_API_KEY "your_api_key_here"

# Windows PowerShell (current session only)
$env:VITAMIN_API_KEY="your_api_key_here"
```

```cmd
:: Windows Command Prompt (current session)
set VITAMIN_API_KEY=your_api_key_here
```

```bash
# Linux / macOS
export VITAMIN_API_KEY="your_api_key_here"
```

> **Offline / Cache mode:** Without an API key or internet connection, pre-verified states are still served locally from `vitamin_cache.json`. For uncached states, the agent gracefully falls back to `DEFEND`.

### 3. Run the demo

```bash
python main.py
```

### 4. Reproduce the runtime benchmark

To reproduce the DAG size and latency measurements reported in the paper (requires a valid `VITAMIN_API_KEY` and internet access for the remote cache-miss pass; `vitamin_cache.json` on disk is left untouched):

```bash
python benchmark.py
```

---

## Runtime Performance

Measured on Windows 11 (CPU-only) against the Behavior Tree baseline, with DAG construction and verification running on a background thread so Pygame maintains a steady 30 FPS:

| Metric | Value |
| :--- | :--- |
| Average DAG size (depth 2) | `85.3` nodes |
| Average DAG size (depth 3, ≤ 50% HP) | `177.3` nodes |
| Planning latency — remote ViTAMiN query (20 samples) | `1557.4 ± 254.2 ms` |
| Planning latency — local disk cache hit (20 samples) | `8.3 ± 7.3 ms` |

---

## Repository Structure

```text
PyFindMe/
├── Backgrounds/            # Arena background assets
├── fonts/                  # UI font files
├── SpriteSheets/           # Fighter animation sprites
├── CTL_bridge.py           # UserPredictor, Kripke Horizon DAG, and ViTAMiN export
├── ai_logic.py             # PureLogicAI (batch verification + Expectimax planner)
├── ai_behavior_tree.py     # Scripted Behavior Tree baseline
├── vitamin_client.py       # ViTAMiN API client and local disk cache manager
├── vitamin_cache.json      # Pre-verified CTL query cache
├── pyFighters.py           # LogicFighters rules and state transitions
├── main.py                 # Entry point, game loop, and UI scenes
├── animator.py             # Character animation controller
├── background_manager.py   # Arena backdrop rendering
├── projectiles.py          # Ranger arrow projectile system
├── tree_viewer.py          # Interactive Kripke DAG inspector ([T])
├── ui_elements.py          # HUD and FindMe Engine side panel
├── vfx.py                  # Clash and guard-break visual effects
├── benchmark.py            # Scripted runtime latency & DAG size benchmark
├── requirements.txt        # Python dependencies
└── .gitignore
```

---

## Citation

A dedicated citation for **PyFindMe** will be added here if and when the paper is accepted for publication. In the meantime, if you use this framework or **LogicFighters** in your research, please cite the earlier *FindMe* works:

```bibtex
@inproceedings{aruta2025findme,
  title     = {FindMe: A Prototype Videogame AI based on CTL with an Optimized Synthesis Algorithm},
  author    = {Aruta, Marco and Malvone, Vadim and Murano, Aniello and Palma, Vincenzo Pio and Romano, Salvatore},
  booktitle = {Proceedings of the 24th International Conference on Autonomous Agents and Multiagent Systems (AAMAS 2025)},
  year      = {2025},
  note      = {Demonstration Track}
}

@inproceedings{romano2026findmereforged,
  title     = {FindMe Reforged: Temporal Logic AI for Richer Videogame Scenarios},
  author    = {Romano, Salvatore and Malvone, Vadim and Murano, Aniello and Palma, Vincenzo Pio},
  booktitle = {Proceedings of the 18th International Conference on Agents and Artificial Intelligence (ICAART 2026)},
  year      = {2026}
}
```

## Acknowledgements

This work has been partially supported by the projects COSMI ALGORITMICI (E63C26000840001), GAMEL (F53C25001420001), IDEAL (HORIZON EUROPE), and SHINE-QC (B69J25000260005).
