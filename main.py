import os
import ctypes

# 1. Evita che Windows 11 applichi il proprio scaling sfocato/pixelato
if os.name == "nt":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

# 2. Usa filtro lineare invece del nearest-neighbor per pygame.SCALED
os.environ["SDL_HINT_RENDER_SCALE_QUALITY"] = "1""""Runtime figures for the CTL agent (PureLogicAI). Run from the PyFindMe folder.
Set the ViTAMiN key in the VITAMIN_API_KEY environment variable."""

import random
import pygame

from CTL_bridge import UserPredictor, generate_vitamin_model
from tree_viewer import TreeViewer
from pyFighters import Action, LogicFightersState
from animator import build_animator
from ui_elements import draw_button, draw_character_hud, draw_findme_panel
from vfx import draw_pixel_shatter, draw_clash_overlay
from projectiles import ArrowManager
from ai_behavior_tree import BehaviorTreeAI
from vitamin_client import VitaminClient
from ai_logic import PureLogicAI
from background_manager import BackgroundManager

ATOMIC_PROPS = [
    "Dead_P", "CanKill_N", "LowHP_P", "HP_Advantage_N", 
    "SpecialReady_N", "Fortified_N", "Threat_P", "CounterReady_N", "Horizon"
]

ACTION_LABELS = {
    Action.ATTACK: "ATTACK",
    Action.DEFEND: "DEFEND",
    Action.COUNTER: "BREAK",
    Action.BUFF: "BUFF",
    Action.SPECIAL: "SPECIAL",
}

ACTION_COLORS = {
    Action.ATTACK: (220, 60, 60),
    Action.DEFEND: (60, 150, 220),
    Action.COUNTER: (220, 180, 40),
    Action.BUFF: (150, 80, 210),
    Action.SPECIAL: (255, 30, 30),
}

ANIM_STATE_MAP = {
    Action.ATTACK: "attack",
    Action.DEFEND: "defend",
    Action.COUNTER: "counter",
    Action.BUFF: "buff",
    Action.SPECIAL: "special",
}

CLASS_OFFSETS = {
    "Warrior": {"ground_offset": 90, "projectile_y_ratio": 0.5, "bow_x_ratio": 0.5},
    "Mage":    {"ground_offset": 180, "projectile_y_ratio": 0.55, "bow_x_ratio": 0.5},
    "Ranger":  {"ground_offset": 180, "projectile_y_ratio": 0.62, "bow_x_ratio": 0.65},
}


class GameGUI:
    def __init__(self):
        pygame.init()
        self.width, self.height = 1440, 810
        self.panel_w = 360
        self.arena_w = self.width - self.panel_w
        self.fullscreen = False
        
        self.window = pygame.display.set_mode((self.width, self.height))
        self.screen = pygame.Surface((self.width, self.height))
        self._render_rect = pygame.Rect(0, 0, self.width, self.height)
        
        pygame.display.set_caption("LogicFighters - Formal Logic Prototype")
        self.clock = pygame.time.Clock()

        ui_f = self._init_ui_fonts()
        self.font_main = ui_f["title"]
        self.font_sub = ui_f["btn"]
        self.font_small = ui_f["mono"]

        self.selected_player_class = "Warrior"
        self.selected_npc_class = "Mage"
        self.selected_ai = "Pure Logic"
        
        self.current_scene = "menu"
        self.state = None
        self.last_result = None
        self.player_action = Action.ATTACK
        self.is_paused = False

        self.anim_delays = {"player": {"state": None, "timer": 0}, "npc": {"state": None, "timer": 0}}
        
        self.shake_timer = 0
        self.clash_timer = 0
        self.fx_delay_timer = 0
        self.break_timer = {"player": 0, "npc": 0}
        self.break_duration = 400
        self.break_delay_timer = 0
        
        self.pending_break = None
        self.target_break = None
        self.pending_clash = False
        self.pending_arrows = []

        self.arrow_manager = ArrowManager()
        self.bt_ai = BehaviorTreeAI()
        self.bg_manager = BackgroundManager("Backgrounds", (self.width, self.height))
        

        self.user_predictor = UserPredictor()
        self.vitamin_client = VitaminClient(api_key= os.environ.get("VITAMIN_API_KEY"))
        
        # 1. IA EURISTICA (Pure Logic)
        self.pure_logic_ai = PureLogicAI(self.vitamin_client, self.user_predictor)
        

        self.active_logic_ai = self.pure_logic_ai
        
        self.tree_viewer = TreeViewer()
        self.horizon_tree = None
        self.show_tree_overlay = False
        self.waiting_for_ai = False
        
        self.last_executed_p_action = None
        self.last_executed_n_action = None
        
        self.show_findme_panel = True
        
        self.update_ui_layout()


    def _get_action_tooltip(self, action):
        p = self.state.player
        s = p.stats
        cls = p.char_class

        if action == Action.ATTACK:
            return f"Standard strike: deals {s['base_dmg']} dmg and builds SP."
        if action == Action.DEFEND:
            return "Blocks incoming attacks and reduces damage. Vulnerable to BREAK."
        if action == Action.COUNTER:
            return f"Guard breaker: {s['counter_crit']} dmg vs DEFEND, {s['counter_weak']} dmg on clash (1-turn CD)."
        if action == Action.SPECIAL:
            return f"Ultimate skill: deals {s['special_dmg']} dmg (requires {s['sp_threshold']} SP)."
        if action == Action.BUFF:
            if cls == "Warrior":
                if p.def_buff_turns > 0:
                    t_lbl = "turn" if p.def_buff_turns == 1 else "turns"
                    return f"Fortify: -{s['buff_def_val']} dmg taken (active: {p.def_buff_turns} {t_lbl} left)."
                return f"Fortify: -{s['buff_def_val']} dmg taken for 2 turns, starting NEXT turn."
            if cls == "Mage":
                return f"Focus: instantly charges +{s['buff_sp_val']} SP toward your Special."
            if cls == "Ranger":
                if p.atk_buff_turns > 0:
                    t_lbl = "turn" if p.atk_buff_turns == 1 else "turns"
                    return f"Sharpen: +{s['buff_atk_val']} attack dmg (active: {p.atk_buff_turns} {t_lbl} left)."
                return f"Sharpen: +{s['buff_atk_val']} attack dmg for 2 turns, starting NEXT turn."
        return ""

    def _present(self):
        win_w, win_h = self.window.get_size()
        if (win_w, win_h) == (self.width, self.height):
            self.window.blit(self.screen, (0, 0))
            self._render_rect = pygame.Rect(0, 0, win_w, win_h)
        else:
            scale = min(win_w / self.width, win_h / self.height)
            new_w, new_h = int(self.width * scale), int(self.height * scale)
            x, y = (win_w - new_w) // 2, (win_h - new_h) // 2
            self._render_rect = pygame.Rect(x, y, new_w, new_h)
            self.window.fill((0, 0, 0))
            scaled = pygame.transform.smoothscale(self.screen, (new_w, new_h))
            self.window.blit(scaled, (x, y))
        pygame.display.flip()
        

    def _get_panel_toggle_rect(self):
        tab_w, tab_h = 26, 78
        tab_y = (self.height - 132) // 2 - tab_h // 2
        return pygame.Rect(self.arena_w - tab_w, tab_y, tab_w, tab_h)

    def _draw_panel_toggle_tab(self, mouse_pos):
        rect = self._get_panel_toggle_rect()
        is_hov = rect.collidepoint(mouse_pos)

        bg_col = (36, 34, 48) if is_hov else (20, 19, 27)
        bdr_col = (225, 175, 70) if is_hov else (68, 65, 85)
        arrow_col = (245, 210, 110) if is_hov else (190, 186, 205)

        pygame.draw.rect(self.screen, (8, 8, 11), rect.move(-2, 3), border_top_left_radius=4, border_bottom_left_radius=4)
        pygame.draw.rect(self.screen, bg_col, rect, border_top_left_radius=4, border_bottom_left_radius=4)
        pygame.draw.rect(self.screen, bdr_col, rect, width=2 if is_hov else 1, border_top_left_radius=4, border_bottom_left_radius=4)
        # Copre il bordo destro per fonderla visivamente col pannello o col bordo schermo
        pygame.draw.line(self.screen, bg_col, (rect.right - 1, rect.top + 2), (rect.right - 1, rect.bottom - 2), 2)

        cx, cy = rect.centerx, rect.centery
        if self.show_findme_panel:
            pts = [(cx - 3, cy - 8), (cx + 5, cy), (cx - 3, cy + 8)]
        else:
            pts = [(cx + 4, cy - 8), (cx - 4, cy), (cx + 4, cy + 8)]
               
        pygame.draw.polygon(self.screen, arrow_col, pts)

    def _toggle_findme_panel(self):
        self.show_findme_panel = not self.show_findme_panel
        self.update_ui_layout()

    def update_ui_layout(self):
        self.arena_w = (self.width - self.panel_w) if self.show_findme_panel else self.width
        arena_cx = self.arena_w // 2
        cx, cy = self.width // 2, self.height // 2
        
        self.arena_layout = {
            "floor_y": 580,
            "player_x": int(self.arena_w * 0.25),
            "npc_x": int(self.arena_w * 0.75),
            "hit_y": 480
        }

        self.menu_buttons = {
            "play": pygame.Rect(cx - 100, cy - 80, 200, 55),
            "options": pygame.Rect(cx - 100, cy, 200, 55),
            "exit": pygame.Rect(cx - 100, cy + 80, 200, 55),
        }
        
        self.play_buttons = {
            "start": pygame.Rect(cx - 120, self.height - 90, 240, 55),
            "back": pygame.Rect(52, 50, 130, 40),
        }
        self.options_buttons = {
            "toggle_fullscreen": pygame.Rect(cx - 150, cy - 27, 300, 55),
            "back": pygame.Rect(cx - 100, cy + 80, 200, 55),
        }
        
        self.pause_buttons = {
            "resume": pygame.Rect(arena_cx - 100, cy - 60, 200, 55),
            "quit_battle": pygame.Rect(arena_cx - 100, cy + 10, 200, 55),
            "quit_game": pygame.Rect(arena_cx - 100, cy + 80, 200, 55),
        }
        
        self.sel_panels = {
            "player": pygame.Rect(cx - 400, cy - 210, 300, 300),
            "npc": pygame.Rect(cx + 100, cy - 210, 300, 300),
            "ai": pygame.Rect(cx - 400, cy + 120, 800, 100)
        }
        
        self.sel_buttons = {
            "p_warrior": pygame.Rect(cx - 350, cy - 130, 200, 45),
            "p_mage":    pygame.Rect(cx - 350, cy - 70,  200, 45),
            "p_ranger":  pygame.Rect(cx - 350, cy - 10,  200, 45),
            
            "n_warrior": pygame.Rect(cx + 150, cy - 130, 200, 45),
            "n_mage":    pygame.Rect(cx + 150, cy - 70,  200, 45),
            "n_ranger":  pygame.Rect(cx + 150, cy - 10,  200, 45),
        }
        
       
        self.sel_buttons["ai_bt"]    = pygame.Rect(cx - 260, cy + 145, 240, 45)
        self.sel_buttons["ai_logic"] = pygame.Rect(cx + 20,  cy + 145, 240, 45)
        
        self.victory_button = pygame.Rect(arena_cx - 120, cy + 60, 240, 50)

    def start_battle(self):
        self.bg_manager.generate_random_scene()
        self.pending_arrows.clear()
        self.state = LogicFightersState(self.selected_player_class, self.selected_npc_class)
        self.current_scene = "battle"
        self.last_result = None
        self.player_action = Action.ATTACK
        self.is_paused = False
        self.waiting_for_ai = False
        self.last_executed_p_action = None
        self.last_executed_n_action = None
        self.arrow_manager.arrows.clear()
        
        # Reset del predittore per la nuova partita
        self.user_predictor.__init__()

        if self.selected_ai == "Pure Logic":
            self.active_logic_ai = self.pure_logic_ai
            self.active_logic_ai.current_plan = []
            self.active_logic_ai.evaluate_post_turn(self.state, None, None)
        
        self.player_animator = build_animator(self.selected_player_class, scale=3.0, facing_right=True)
        self.npc_animator = build_animator(self.selected_npc_class, scale=3.0, facing_right=False)

    def get_character_rect(self, role, base_x, floor_y):
        char_class = self.selected_player_class if role == "player" else self.selected_npc_class
        animator = self.player_animator if role == "player" else self.npc_animator
        offset = CLASS_OFFSETS.get(char_class, {}).get("ground_offset", 0)
        img = animator.get_image()
        if img:
            return img.get_rect(midbottom=(base_x, floor_y + offset))
        return pygame.Rect(base_x - 30, floor_y - 120, 60, 120)

    def get_projectile_spawn_point(self, role, rect):
        char_class = self.selected_player_class if role == "player" else self.selected_npc_class
        conf = CLASS_OFFSETS.get(char_class, {})
        ratio_y = conf.get("projectile_y_ratio", 0.5)
        ratio_x = conf.get("bow_x_ratio", 0.5)
        
        spawn_y = rect.bottom - (rect.height * ratio_y)
        
        if role == "player":
            spawn_x = rect.left + (rect.width * ratio_x)
        else:
            spawn_x = rect.right - (rect.width * ratio_x)
            
        return (spawn_x, spawn_y)

    def resolve_turn(self):
        if self.waiting_for_ai:
            return

        if self.selected_ai == "Behavior Tree":
            self.state.npc.char_class = self.selected_npc_class
            npc_action = self.bt_ai.decide_action(self.state, npc_role="npc")
            self.finalize_turn(npc_action)
            
        elif self.selected_ai in ["Pure Logic", "Neuro-Symbolic"]:
            self.state.npc.char_class = self.selected_npc_class
            npc_action = self.active_logic_ai.decide_action(
                self.state, 
                last_player_action=self.last_executed_p_action, 
                last_npc_action=self.last_executed_n_action
            )
            
            if npc_action == "THINKING":
                self.waiting_for_ai = True
            else:
                self.finalize_turn(npc_action)
                
        else:
            self.finalize_turn(Action.DEFEND)

    def finalize_turn(self, npc_action):
        self.user_predictor.record_action(self.state.player, self.player_action)
        
        self.last_executed_p_action = self.player_action
        self.last_executed_n_action = npc_action
        
        self.last_result = self.state.apply_action_resolution(self.player_action, npc_action)
        
        p_state = ANIM_STATE_MAP.get(self.last_executed_p_action, "idle")
        n_state = ANIM_STATE_MAP.get(npc_action, "idle")
        p_delay, n_delay = 0, 0
        self.break_timer = {"player": 0, "npc": 0}
        
        clash_actions = [Action.ATTACK, Action.SPECIAL, Action.COUNTER]
        
        if self.player_action in clash_actions and npc_action in clash_actions:
            if self.player_action != Action.SPECIAL:
                p_state = "clash" if self.player_action == Action.ATTACK else "counter_clash"
            if npc_action != Action.SPECIAL:
                n_state = "clash" if npc_action == Action.ATTACK else "counter_clash"
            self.fx_delay_timer = 320 
            self.pending_clash = True
            self.pending_break = None

        elif self.player_action == Action.COUNTER and npc_action == Action.DEFEND:
            p_delay, n_delay = 0, 190
            n_state = "hit"
            self.fx_delay_timer = 190 
            self.pending_clash = False
            self.pending_break = "npc"
            
        elif self.player_action == Action.DEFEND and npc_action == Action.COUNTER:
            p_delay, n_delay = 190, 0
            p_state = "hit"
            self.fx_delay_timer = 190 
            self.pending_clash = False
            self.pending_break = "player"

        else:
            self.pending_break = None
            if npc_action in clash_actions:
                p_delay = 120
                if self.player_action == Action.DEFEND:
                    p_state = "block"
                elif self.player_action == Action.BUFF:
                    p_state = "buff"
                    self.fx_delay_timer = 120
                    self.pending_clash = True
                elif self.last_result.get('npc_damage', 0) > 0:
                    p_state = "hit"
                    
            if self.player_action in clash_actions:
                n_delay = 120
                if npc_action == Action.DEFEND:
                    n_state = "block"
                elif npc_action == Action.BUFF:
                    n_state = "buff"
                    self.fx_delay_timer = 120
                    self.pending_clash = True
                elif self.last_result.get('player_damage', 0) > 0:
                    n_state = "hit"

        p_rect = self.get_character_rect("player", self.arena_layout["player_x"], self.arena_layout["floor_y"])
        n_rect = self.get_character_rect("npc", self.arena_layout["npc_x"], self.arena_layout["floor_y"])
        p_origin = self.get_projectile_spawn_point("player", p_rect)
        n_origin = self.get_projectile_spawn_point("npc", n_rect)

        arrow_release_delay = 250

        if self.selected_player_class == "Ranger":
            if self.player_action in [Action.ATTACK, Action.COUNTER]:
                self.pending_arrows.append({"timer": arrow_release_delay, "type": "shot", "start": p_origin, "target": n_rect.center})
            elif self.player_action == Action.SPECIAL:
                self.pending_arrows.append({"timer": arrow_release_delay + 150, "type": "rain", "x": n_rect.centerx, "y": self.arena_layout["floor_y"]})

        if self.selected_npc_class == "Ranger":
            if npc_action in [Action.ATTACK, Action.COUNTER]:
                self.pending_arrows.append({"timer": arrow_release_delay, "type": "shot", "start": n_origin, "target": p_rect.center})
            elif npc_action == Action.SPECIAL:
                self.pending_arrows.append({"timer": arrow_release_delay + 150, "type": "rain", "x": p_rect.centerx, "y": self.arena_layout["floor_y"]})

        if p_delay > 0:
            self.anim_delays["player"] = {"state": p_state, "timer": p_delay}
        else:
            self.player_animator.set_state(p_state)

        if n_delay > 0:
            self.anim_delays["npc"] = {"state": n_state, "timer": n_delay}
        else:
            self.npc_animator.set_state(n_state)

        if self.player_action not in self.get_active_buttons():
            self.player_action = Action.ATTACK
            
        valid_actions = [a for a, d in self.get_active_buttons().items() if not d["disabled"]]
        if valid_actions and self.player_action not in valid_actions:
            self.player_action = valid_actions[0]
        
        if self.selected_ai in ["Pure Logic", "Neuro-Symbolic"] and not self.state.is_finished():
            self.active_logic_ai.evaluate_post_turn(self.state, self.last_executed_p_action, self.last_executed_n_action)
        
    def get_active_buttons(self):
        buttons = {}
        p1 = self.state.player
        primary_action = Action.SPECIAL if p1.sp >= p1.stats["sp_threshold"] else Action.ATTACK
        actions = [primary_action, Action.DEFEND, Action.COUNTER, Action.BUFF]
        
        btn_width, btn_height, spacing = 150, 50, 20
        total_width = (len(actions) * btn_width) + ((len(actions) - 1) * spacing)
        start_x = (self.arena_w // 2) - (total_width // 2)
        y_pos = self.height - 120
        
        active_buff_turns = max(p1.def_buff_turns, p1.atk_buff_turns)
        
        for i, action in enumerate(actions):
            x = start_x + (i * (btn_width + spacing))
            
            is_cooldown = False
            cooldown_turns = 0
            
            if action == Action.COUNTER and getattr(self, 'last_executed_p_action', None) == Action.COUNTER:
                is_cooldown = True
                cooldown_turns = 1
                
            if action == Action.BUFF:
                if active_buff_turns > 0:
                    is_cooldown = True
                    cooldown_turns = active_buff_turns
                elif p1.char_class == "Mage" and p1.sp >= p1.stats["sp_threshold"]:
                    is_cooldown = True
                    cooldown_turns = 1
            
            buttons[action] = {
                "rect": pygame.Rect(x, y_pos, btn_width, btn_height),
                "disabled": is_cooldown,
                "cooldown_turns": cooldown_turns
            }
        return buttons

    def _init_ui_fonts(self):
        if hasattr(self, "_ui_fonts"):
            return self._ui_fonts

        base_dir = os.path.dirname(os.path.abspath(__file__))

        def load_cp(filename, size, bold=True):
            path = os.path.join(base_dir, "fonts", filename)
            if os.path.exists(path):
                return pygame.font.Font(path, size)
            return pygame.font.SysFont("bahnschrift", size, bold=bold)

        self._ui_fonts = {
            "title": load_cp("ChakraPetch-Bold.ttf", 68, bold=True),
            "section": load_cp("ChakraPetch-Bold.ttf", 38, bold=True),
            "btn": load_cp("ChakraPetch-SemiBold.ttf", 21, bold=True),
            "sub": load_cp("ChakraPetch-Medium.ttf", 18, bold=False),
            "label": load_cp("ChakraPetch-SemiBold.ttf", 16, bold=True),
            "mono": pygame.font.SysFont("consolas", 14),
        }
        return self._ui_fonts

    def _get_logical_mouse(self):
        mx, my = pygame.mouse.get_pos()
        if self._render_rect.width > 0:
            mx = int((mx - self._render_rect.x) * (self.width / self._render_rect.width))
            my = int((my - self._render_rect.y) * (self.height / self._render_rect.height))
        return mx, my

    def _draw_arcade_frame(self):
        """Sfondo antracite con cornice tattica ad angoli netti."""
        self.screen.fill((16, 15, 20))
        # Cornice esterna sottile
        margin = 28
        frame = pygame.Rect(margin, margin, self.width - margin * 2, self.height - margin * 2)
        pygame.draw.rect(self.screen, (38, 36, 48), frame, width=1)

        # Staffe angolari in oro spento
        c_col = (225, 175, 70)
        L = 22
        corners = [
            ((frame.left, frame.top), (frame.left + L, frame.top), (frame.left, frame.top + L)),
            ((frame.right, frame.top), (frame.right - L, frame.top), (frame.right, frame.top + L)),
            ((frame.left, frame.bottom), (frame.left + L, frame.bottom), (frame.left, frame.bottom - L)),
            ((frame.right, frame.bottom), (frame.right - L, frame.bottom), (frame.right, frame.bottom - L)),
        ]
        for p0, p1, p2 in corners:
            pygame.draw.line(self.screen, c_col, p0, p1, 3)
            pygame.draw.line(self.screen, c_col, p0, p2, 3)

    def _draw_action_tooltip(self, text, anchor_rect):
        f = self._init_ui_fonts()
        txt_s = f["mono"].render(text, True, (240, 238, 245))
        pad_x, pad_y = 14, 8
        box_w = txt_s.get_width() + pad_x * 2
        box_h = txt_s.get_height() + pad_y * 2

        box_x = max(16, min(self.arena_w - box_w - 16, anchor_rect.centerx - box_w // 2))
        box_y = anchor_rect.top - box_h - 14
        box_rect = pygame.Rect(box_x, box_y, box_w, box_h)

        pygame.draw.rect(self.screen, (8, 8, 11), box_rect.move(0, 4), border_radius=2)
        pygame.draw.rect(self.screen, (20, 19, 27), box_rect, border_radius=2)
        pygame.draw.rect(self.screen, (225, 175, 70), box_rect, width=1, border_radius=2)
        self.screen.blit(txt_s, txt_s.get_rect(center=box_rect.center))
        
        
    def _draw_arcade_button(self, rect, label, base_col, hover_col, border_col, is_hover):
        f = self._init_ui_fonts()
        draw_rect = rect.move(0, 2) if is_hover else rect
        shadow_rect = rect.move(0, 5)

        pygame.draw.rect(self.screen, (8, 8, 11), shadow_rect, border_radius=2)
        pygame.draw.rect(self.screen, hover_col if is_hover else base_col, draw_rect, border_radius=2)
        pygame.draw.rect(self.screen, border_col if is_hover else (65, 62, 78), draw_rect, width=2, border_radius=2)

        txt = f"> {label} <" if is_hover else label
        if f["btn"].size(txt)[0] > draw_rect.width - 14:
            txt = label

        txt_col = (255, 250, 240) if is_hover else (225, 222, 232)
        surf = f["btn"].render(txt, True, txt_col)
        self.screen.blit(surf, surf.get_rect(center=draw_rect.center))

    def draw_menu(self):
        f = self._init_ui_fonts()
        cx, cy = self.width // 2, self.height // 2
        self._draw_arcade_frame()

        # Titolo bicolore ad alto contrasto con ombra dura
        t1 = f["title"].render("LOGIC", True, (245, 242, 235))
        t2 = f["title"].render("FIGHTERS", True, (225, 80, 65))
        t1_sh = f["title"].render("LOGIC", True, (8, 8, 12))
        t2_sh = f["title"].render("FIGHTERS", True, (8, 8, 12))

        total_w = t1.get_width() + t2.get_width() + 10
        start_x = cx - total_w // 2
        title_y = cy - 235

        self.screen.blit(t1_sh, (start_x + 4, title_y + 4))
        self.screen.blit(t2_sh, (start_x + t1.get_width() + 14, title_y + 4))
        self.screen.blit(t1, (start_x, title_y))
        self.screen.blit(t2, (start_x + t1.get_width() + 10, title_y))

        # Sottotitolo e linea divisoria netta
        sub_txt = (
            "PYFINDME  //  LIVE CTL MODEL CHECKING & PLAYER MODELING"
        )
        sub_s = f["sub"].render(sub_txt, True, (225, 175, 70))
        self.screen.blit(sub_s, sub_s.get_rect(center=(cx, title_y + 84)))
        pygame.draw.line(self.screen, (55, 52, 68), (cx - 260, title_y + 108), (cx + 260, title_y + 108), 2)

        # Pulsanti arcade
        mouse_pos = self._get_logical_mouse()
        styles = {
            "play":    ("START MATCH", (185, 55, 48),  (215, 70, 60),  (245, 195, 90)),
            "options": ("OPTIONS",     (34, 33, 44),   (48, 46, 62),   (225, 175, 70)),
            "exit":    ("QUIT",        (28, 26, 34),   (65, 32, 36),   (220, 85, 80)),
        }
        for key, rect in self.menu_buttons.items():
            label, base_c, hov_c, bdr_c = styles[key]
            self._draw_arcade_button(rect, label, base_c, hov_c, bdr_c, rect.collidepoint(mouse_pos))

        # Riga tecnica discreta in basso (senza barra pesante)
        cache_n = len(self.vitamin_client.cache)
        foot_txt = (f"ENGINE: {self.selected_ai.upper()}   |   CACHE: {cache_n:,} STATES")
        foot = f["mono"].render(foot_txt, True, (115, 112, 130))
        self.screen.blit(foot, foot.get_rect(center=(cx, self.height - 54)))

        self._present()

    def draw_options(self):
        f = self._init_ui_fonts()
        cx, cy = self.width // 2, self.height // 2
        self._draw_arcade_frame()

        title_sh = f["section"].render("SYSTEM OPTIONS", True, (8, 8, 12))
        title_s = f["section"].render("SYSTEM OPTIONS", True, (245, 242, 235))
        self.screen.blit(title_sh, title_sh.get_rect(center=(cx + 3, cy - 167)))
        self.screen.blit(title_s, title_s.get_rect(center=(cx, cy - 170)))
        pygame.draw.line(self.screen, (225, 175, 70), (cx - 120, cy - 135), (cx + 120, cy - 135), 2)

        mouse_pos = self._get_logical_mouse()

        fs_rect = self.options_buttons["toggle_fullscreen"]
        fs_label = "FULLSCREEN: ON" if self.fullscreen else "FULLSCREEN: OFF"
        fs_base = (42, 130, 82) if self.fullscreen else (145, 52, 48)
        fs_hov = (54, 158, 100) if self.fullscreen else (175, 65, 60)
        self._draw_arcade_button(fs_rect, fs_label, fs_base, fs_hov, (245, 210, 110), fs_rect.collidepoint(mouse_pos))

        back_rect = self.options_buttons["back"]
        self._draw_arcade_button(back_rect, "BACK", (34, 33, 44), (48, 46, 62), (225, 175, 70), back_rect.collidepoint(mouse_pos))

        hint = f["mono"].render("RESOLUTION: 1440x810 LOGICAL (SCALED TO NATIVE MONITOR IN FULLSCREEN)", True, (115, 112, 130))
        self.screen.blit(hint, hint.get_rect(center=(cx, self.height - 54)))

        self._present()

    def handle_options_events(self, event):
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        
        if self.options_buttons["toggle_fullscreen"].collidepoint(event.pos):
            self.fullscreen = not self.fullscreen
            if self.fullscreen:
                self.window = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            else:
                self.window = pygame.display.set_mode((self.width, self.height))
        elif self.options_buttons["back"].collidepoint(event.pos):
            self.current_scene = "menu"

    def draw_character_selection(self):
        f = self._init_ui_fonts()
        cx, cy = self.width // 2, self.height // 2
        self._draw_arcade_frame()

        mouse_pos = self._get_logical_mouse()

        # Pulsante Back in alto a sinistra
        back_r = self.play_buttons["back"]
        self._draw_arcade_button(back_r, "BACK", (34, 33, 44), (48, 46, 62), (225, 175, 70), back_r.collidepoint(mouse_pos))

        # Titolo Match Setup
        title_sh = f["section"].render("MATCH SETUP", True, (8, 8, 12))
        title_s = f["section"].render("MATCH SETUP", True, (245, 242, 235))
        self.screen.blit(title_sh, title_sh.get_rect(center=(cx + 3, 73)))
        self.screen.blit(title_s, title_s.get_rect(center=(cx, 70)))
        pygame.draw.line(self.screen, (225, 175, 70), (cx - 120, 102), (cx + 120, 102), 2)

        # Pannelli ad angoli netti con barra superiore colorata
        panel_accents = {
            "player": (75, 175, 235),
            "npc":    (225, 80, 65),
            "ai":     (225, 175, 70),
        }
        for key, panel in self.sel_panels.items():
            pygame.draw.rect(self.screen, (22, 21, 29), panel, border_radius=2)
            pygame.draw.rect(self.screen, (52, 50, 66), panel, width=1, border_radius=2)
            pygame.draw.rect(self.screen, panel_accents[key], (panel.x, panel.y, panel.width, 3))

        titles = [
            ("PLAYER CLASS", cx - 250, cy - 180, (120, 200, 245)),
            ("NPC CLASS",    cx + 250, cy - 180, (240, 105, 90)),
            ("AI CORE",      cx,       cy + 102, (235, 190, 85)),
        ]
        for text, tx, ty, col in titles:
            lbl = f["label"].render(text, True, col)
            self.screen.blit(lbl, lbl.get_rect(center=(tx, ty)))

        btn_config = {
            "p_warrior": ("WARRIOR",        self.selected_player_class == "Warrior", (55, 130, 195)),
            "p_mage":    ("MAGE",           self.selected_player_class == "Mage",    (55, 130, 195)),
            "p_ranger":  ("RANGER",         self.selected_player_class == "Ranger",  (55, 130, 195)),
            "n_warrior": ("WARRIOR",        self.selected_npc_class == "Warrior",    (185, 60, 52)),
            "n_mage":    ("MAGE",           self.selected_npc_class == "Mage",       (185, 60, 52)),
            "n_ranger":  ("RANGER",         self.selected_npc_class == "Ranger",     (185, 60, 52)),
            "ai_bt":     ("BEHAVIOR TREE",  self.selected_ai == "Behavior Tree",     (175, 130, 42)),
            "ai_logic":  ("PURE LOGIC",     self.selected_ai == "Pure Logic",        (175, 130, 42)),
            "ai_neuro":  ("NEURO-SYMBOLIC", self.selected_ai == "Neuro-Symbolic",    (175, 130, 42)),
        }

        for key, rect in self.sel_buttons.items():
            label, is_sel, sel_col = btn_config[key]
            is_hov = rect.collidepoint(mouse_pos)
            base_c = sel_col if is_sel else (32, 31, 42)
            hov_c = tuple(min(255, c + 22) for c in base_c)
            bdr_c = (245, 210, 110) if is_sel else (150, 145, 170)
            self._draw_arcade_button(rect, label, base_c, hov_c, bdr_c, is_hov or is_sel)

        start_r = self.play_buttons["start"]
        self._draw_arcade_button(start_r, "START BATTLE", (42, 138, 82), (56, 168, 102), (245, 210, 110), start_r.collidepoint(mouse_pos))
        self._present()

    def handle_selection_events(self, event):
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        
        if self.play_buttons["back"].collidepoint(event.pos):
            self.current_scene = "menu"
        elif self.play_buttons["start"].collidepoint(event.pos):
            self.start_battle()

        actions = {
            "p_warrior": lambda: setattr(self, "selected_player_class", "Warrior"),
            "p_mage":    lambda: setattr(self, "selected_player_class", "Mage"),
            "p_ranger":  lambda: setattr(self, "selected_player_class", "Ranger"),
            "n_warrior": lambda: setattr(self, "selected_npc_class", "Warrior"),
            "n_mage":    lambda: setattr(self, "selected_npc_class", "Mage"),
            "n_ranger":  lambda: setattr(self, "selected_npc_class", "Ranger"),
            "ai_bt":     lambda: setattr(self, "selected_ai", "Behavior Tree"),
            "ai_logic":  lambda: setattr(self, "selected_ai", "Pure Logic"),
            "ai_neuro":  lambda: setattr(self, "selected_ai", "Neuro-Symbolic"),
        }
        
        for key, rect in self.sel_buttons.items():
            if rect.collidepoint(event.pos):
                actions[key]()

    def draw_battle(self):
        self.bg_manager.draw(self.screen)

        # HUD Player
        draw_character_hud(
            self.screen, self.font_sub, self.font_small,
            pos=(40, 40),
            current_hp=self.state.player.hp, max_hp=self.state.player.stats["max_hp"],
            current_sp=self.state.player.sp, max_sp=self.state.player.stats["sp_threshold"],
            title="Wiser", subtitle=self.selected_player_class,
            is_right_aligned=False,
            atk_buff_turns=self.state.player.atk_buff_turns,
            def_buff_turns=self.state.player.def_buff_turns  
        )

        # HUD NPC
        draw_character_hud(
            self.screen, self.font_sub, self.font_small,
            pos=(self.arena_w - 40, 40),
            current_hp=self.state.npc.hp, max_hp=self.state.npc.stats["max_hp"],
            current_sp=self.state.npc.sp, max_sp=self.state.npc.stats["sp_threshold"],
            title="Evilon", subtitle=self.selected_npc_class,
            is_right_aligned=True,
            atk_buff_turns=self.state.npc.atk_buff_turns,    
            def_buff_turns=self.state.npc.def_buff_turns     
        )
        
      
        f = self._init_ui_fonts()
        mouse_pos = self._get_logical_mouse()

        bar_h = 132
        bottom_bar = pygame.Surface((self.arena_w, bar_h), pygame.SRCALPHA)
        bottom_bar.fill((16, 15, 20, 230))
        pygame.draw.line(bottom_bar, (225, 175, 70), (0, 0), (self.arena_w, 0), 2)
        self.screen.blit(bottom_bar, (0, self.height - bar_h))

        hovered_tooltip = None
        for action, data in self.get_active_buttons().items():
            rect = data["rect"]
            disabled = data["disabled"]
            cooldown_turns = data["cooldown_turns"]
            label = ACTION_LABELS.get(action, action.name)
            is_hov = rect.collidepoint(mouse_pos)

            if is_hov:
                hovered_tooltip = (self._get_action_tooltip(action), rect)

            if disabled:
                self._draw_arcade_button(rect, label, (36, 35, 42), (36, 35, 42), (65, 62, 75), False)
                hint = f["mono"].render(f"COOLDOWN ({cooldown_turns})", True, (225, 90, 80))
                self.screen.blit(hint, hint.get_rect(center=(rect.centerx, rect.bottom + 14)))
            else:
                base_c = ACTION_COLORS[action]
                hov_c = tuple(min(255, c + 25) for c in base_c)
                is_sel = (self.player_action == action)
                bdr_c = (245, 210, 110) if is_sel else (200, 195, 210)
                self._draw_arcade_button(rect, label, base_c, hov_c, bdr_c, is_sel or is_hov)

        if hovered_tooltip and not self.is_paused and not self.show_tree_overlay and not self.state.is_finished():
            self._draw_action_tooltip(*hovered_tooltip)
            
        if self.last_result and self.last_executed_p_action and self.last_executed_n_action:
            p_act_lbl = ACTION_LABELS.get(self.last_executed_p_action, self.last_executed_p_action.name)
            n_act_lbl = ACTION_LABELS.get(self.last_executed_n_action, self.last_executed_n_action.name)
            p_act_col = ACTION_COLORS.get(self.last_executed_p_action, (245, 242, 235))
            n_act_col = ACTION_COLORS.get(self.last_executed_n_action, (245, 242, 235))

            # Riga 1: Mosse eseguite
            segments = [
                ("WISER: ", (120, 200, 245)),
                (p_act_lbl, p_act_col),
                ("   VS   ", (225, 175, 70)),
                ("EVILON: ", (240, 105, 90)),
                (n_act_lbl, n_act_col),
            ]
            total_w = sum(f["btn"].size(txt)[0] for txt, _ in segments)
            cur_x = (self.arena_w // 2) - (total_w // 2)
            row1_y = 132

            for txt, col in segments:
                out_s = f["btn"].render(txt, True, (8, 8, 12))
                for dx, dy in [(-2, 0), (2, 0), (0, -2), (0, 2)]:
                    self.screen.blit(out_s, (cur_x + dx, row1_y + dy))
                txt_s = f["btn"].render(txt, True, col)
                self.screen.blit(txt_s, (cur_x, row1_y))
                cur_x += txt_s.get_width()

            # Riga 2: Turno e danni
            info_str = f"TURN {self.last_result['turn']-1}  |  PLAYER DEALT: {self.last_result['player_damage']} DMG  |  NPC DEALT: {self.last_result['npc_damage']} DMG"
            center_pos = (self.arena_w // 2, 170)
            outline_surf = f["label"].render(info_str, True, (8, 8, 12))
            for dx, dy in [(-2, 0), (2, 0), (0, -2), (0, 2)]:
                self.screen.blit(outline_surf, outline_surf.get_rect(center=(center_pos[0] + dx, center_pos[1] + dy)))
            info_surf = f["label"].render(info_str, True, (230, 228, 238))
            self.screen.blit(info_surf, info_surf.get_rect(center=center_pos))
            
        sx, sy = 0, 0
        if self.shake_timer > 0:
            intensity = int((self.shake_timer / 250) * 8)
            sx = random.randint(-intensity, intensity)
            sy = random.randint(-intensity, intensity)

        render_floor_y = self.arena_layout["floor_y"] + sy
        p_base_x = self.arena_layout["player_x"] + sx
        n_base_x = self.arena_layout["npc_x"] + sx

        p_rect = self.get_character_rect("player", p_base_x, render_floor_y)
        p_img = self.player_animator.get_image()
        if p_img:
            self.screen.blit(p_img, p_rect)

        n_rect = self.get_character_rect("npc", n_base_x, render_floor_y)
        n_img = self.npc_animator.get_image()
        if n_img:
            self.screen.blit(n_img, n_rect)

        draw_clash_overlay(self.screen, self.arena_w, self.height, self.clash_timer)
        draw_pixel_shatter(self.screen, (p_base_x, self.arena_layout["hit_y"] + sy), self.break_timer["player"], self.break_duration)
        draw_pixel_shatter(self.screen, (n_base_x, self.arena_layout["hit_y"] + sy), self.break_timer["npc"], self.break_duration)

        self.arrow_manager.draw(self.screen)
        
        if self.state.is_finished():
            f = self._init_ui_fonts()
            mouse_pos = self._get_logical_mouse()

            overlay = pygame.Surface((self.arena_w, self.height), pygame.SRCALPHA)
            overlay.fill((10, 10, 14, 210))
            self.screen.blit(overlay, (0, 0))

            cx, cy = self.arena_w // 2, self.height // 2
            banner_rect = pygame.Rect(cx - 260, cy - 155, 520, 310)

            if self.state.winner() == "Player":
                accent_col = (235, 185, 65)
                win_text = "VICTORY"
                survivor_hp = self.state.player.hp
            elif self.state.winner() == "NPC":
                accent_col = (225, 75, 65)
                win_text = "DEFEAT"
                survivor_hp = self.state.npc.hp
            else:
                accent_col = (145, 145, 160)
                win_text = "DRAW"
                survivor_hp = 0

            pygame.draw.rect(self.screen, (8, 8, 11), banner_rect.move(0, 6), border_radius=2)
            pygame.draw.rect(self.screen, (20, 19, 27), banner_rect, border_radius=2)
            pygame.draw.rect(self.screen, (55, 52, 68), banner_rect, width=2, border_radius=2)
            pygame.draw.rect(self.screen, accent_col, (banner_rect.x, banner_rect.y, banner_rect.width, 4))

            msg_sh = f["title"].render(win_text, True, (8, 8, 12))
            msg = f["title"].render(win_text, True, accent_col)
            self.screen.blit(msg_sh, msg_sh.get_rect(center=(cx + 3, cy - 67)))
            self.screen.blit(msg, msg.get_rect(center=(cx, cy - 70)))

            turns = self.last_result['turn'] - 1 if self.last_result else 0
            stats_txt = f"REMAINING HP: {survivor_hp}   |   TURNS: {turns}" if survivor_hp != 0 else f"TURNS PLAYED: {turns}"
            stats_s = f["sub"].render(stats_txt, True, (195, 192, 208))
            self.screen.blit(stats_s, stats_s.get_rect(center=(cx, cy + 8)))

            v_btn = self.victory_button
            self._draw_arcade_button(v_btn, "RETURN TO MENU", (38, 36, 48), (58, 55, 74), accent_col, v_btn.collidepoint(mouse_pos))
        else:
            if self.waiting_for_ai:
                hint = self.font_small.render("AI Computing Formal Proof...", True, (255, 200, 50))
            else:
                hint = self.font_small.render("Press SPACE to resolve turn (ESC for Pause)", True, (120, 130, 140))
            self.screen.blit(hint, hint.get_rect(center=(self.arena_w // 2, self.height - 40)))

        if self.is_paused:
            f = self._init_ui_fonts()
            mouse_pos = self._get_logical_mouse()

            overlay = pygame.Surface((self.arena_w, self.height), pygame.SRCALPHA)
            overlay.fill((10, 10, 14, 215))
            self.screen.blit(overlay, (0, 0))

            cx, cy = self.arena_w // 2, self.height // 2
            pause_sh = f["section"].render("PAUSED", True, (8, 8, 12))
            pause_t = f["section"].render("PAUSED", True, (245, 242, 235))
            self.screen.blit(pause_sh, pause_sh.get_rect(center=(cx + 3, cy - 137)))
            self.screen.blit(pause_t, pause_t.get_rect(center=(cx, cy - 140)))
            pygame.draw.line(self.screen, (225, 175, 70), (cx - 90, cy - 108), (cx + 90, cy - 108), 2)

            p_styles = {
                "resume":      ("RESUME",      (42, 138, 82), (56, 168, 102), (245, 210, 110)),
                "quit_battle": ("QUIT BATTLE", (155, 105, 35), (185, 128, 45), (245, 210, 110)),
                "quit_game":   ("QUIT GAME",   (155, 45, 42), (188, 58, 54),  (245, 150, 140)),
            }
            for key, (lbl, bc, hc, bdr) in p_styles.items():
                r = self.pause_buttons[key]
                self._draw_arcade_button(r, lbl, bc, hc, bdr, r.collidepoint(mouse_pos))

        inspect_btn = pygame.Rect(self.arena_w - 205, self.height - 50, 185, 36)
        self._draw_arcade_button(inspect_btn, "INSPECT TREE [T]", (34, 33, 44), (52, 50, 68), (225, 175, 70), inspect_btn.collidepoint(mouse_pos))


        if self.show_findme_panel:
            panel_rect = pygame.Rect(self.arena_w, 0, self.panel_w, self.height)
            draw_findme_panel(
                self.screen, panel_rect, self.font_sub, self.font_small,
                self.selected_ai, self.active_logic_ai, self.user_predictor,
                self.vitamin_client, self.state, self.waiting_for_ai
            )
        
        panel_rect = pygame.Rect(self.arena_w, 0, self.panel_w, self.height)
        
        # Abilitato il TreeViewer sia per Pure Logic sia per Neuro-Symbolic!
        self._draw_panel_toggle_tab(mouse_pos)
        if self.show_tree_overlay and self.selected_ai in ["Pure Logic", "Neuro-Symbolic"] and getattr(self.active_logic_ai, "horizon_tree", None):
            self.tree_viewer.draw(
                self.screen, self.active_logic_ai.horizon_tree,
                self.font_sub, self.font_small,
                self.arena_w, self.height
            )

        self._present()

    def handle_battle_events(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if self.show_tree_overlay:
                self.show_tree_overlay = False
            else:
                self.is_paused = not self.is_paused
            return

        if self.is_paused:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self.pause_buttons["resume"].collidepoint(event.pos):
                    self.is_paused = False
                elif self.pause_buttons["quit_battle"].collidepoint(event.pos):
                    self.is_paused = False
                    self.current_scene = "menu"
                elif self.pause_buttons["quit_game"].collidepoint(event.pos):
                    pygame.quit()
                    raise SystemExit
                elif self._get_panel_toggle_rect().collidepoint(event.pos):
                    self._toggle_findme_panel()
            return

        if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE and not self.state.is_finished():
            if not self.waiting_for_ai:
                self.resolve_turn()

        if event.type == pygame.KEYDOWN and event.key == pygame.K_t:
            self.show_tree_overlay = not self.show_tree_overlay
            return

        if event.type == pygame.KEYDOWN and event.key == pygame.K_e:
            active_tree = getattr(self.active_logic_ai, "horizon_tree", None)
            if active_tree:
                model_text = generate_vitamin_model(active_tree)
                with open("model.txt", "w", encoding="utf-8") as f:
                    f.write(model_text)
                print("📄 Modello Kripke esportato in model.txt!")        

        if self.show_tree_overlay:
            self.tree_viewer.handle_event(event)
            return        

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._get_panel_toggle_rect().collidepoint(event.pos):
                self._toggle_findme_panel()
                return

            inspect_btn = pygame.Rect(self.arena_w - 205, self.height - 50, 185, 36)
            
            if inspect_btn.collidepoint(event.pos):
                self.show_tree_overlay = not self.show_tree_overlay
                return

            if self.state.is_finished() and self.victory_button.collidepoint(event.pos):
                self.current_scene = "menu"
                return

            for action, data in self.get_active_buttons().items():
                if data["rect"].collidepoint(event.pos) and not data["disabled"]:
                    self.player_action = action
                    break

    def run(self):
        running = True
        while running:
            dt = self.clock.tick(30)
            
            for event in pygame.event.get():
                if hasattr(event, "pos") and self._render_rect.width > 0:
                    rx = (event.pos[0] - self._render_rect.x) * (self.width / self._render_rect.width)
                    ry = (event.pos[1] - self._render_rect.y) * (self.height / self._render_rect.height)
                    event = pygame.event.Event(event.type, {**event.dict, "pos": (int(rx), int(ry))})
                    
                if event.type == pygame.QUIT:
                    running = False
                elif self.current_scene == "menu":
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        if self.menu_buttons["play"].collidepoint(event.pos):
                            self.current_scene = "selection"
                        elif self.menu_buttons["options"].collidepoint(event.pos):
                            self.current_scene = "options"
                        elif self.menu_buttons["exit"].collidepoint(event.pos):
                            running = False
                elif self.current_scene == "selection":
                    self.handle_selection_events(event)
                elif self.current_scene == "options":
                    self.handle_options_events(event)
                elif self.current_scene == "battle":
                    self.handle_battle_events(event)

            if self.current_scene == "battle" and not self.is_paused:
                
                if self.waiting_for_ai:
                    npc_action = self.active_logic_ai.decide_action(
                        self.state, 
                        last_player_action=self.last_executed_p_action, 
                        last_npc_action=self.last_executed_n_action
                    )
                    if npc_action != "THINKING":
                        self.waiting_for_ai = False
                        self.finalize_turn(npc_action)

                self.arrow_manager.update(dt)
                
                for p in self.pending_arrows:
                    p["timer"] -= dt
                    if p["timer"] <= 0:
                        if p["type"] == "shot":
                            self.arrow_manager.spawn_shot(p["start"], p["target"])
                        elif p["type"] == "rain":
                            self.arrow_manager.spawn_rain(p["x"], p["y"])
                self.pending_arrows = [p for p in self.pending_arrows if p["timer"] > 0]
                
                if self.fx_delay_timer > 0:
                    self.fx_delay_timer -= dt
                    if self.fx_delay_timer <= 0:
                        self.shake_timer = 250
                        if getattr(self, "pending_clash", False):
                            self.clash_timer = 200
                            self.pending_clash = False
                        if getattr(self, "pending_break", None):
                            self.break_delay_timer = 150
                            self.target_break = self.pending_break
                            self.pending_break = None

                if self.break_delay_timer > 0:
                    self.break_delay_timer -= dt
                    if self.break_delay_timer <= 0 and getattr(self, "target_break", None):
                        self.break_timer[self.target_break] = self.break_duration
                        self.target_break = None

                if self.shake_timer > 0:
                    self.shake_timer -= dt
                if self.clash_timer > 0:
                    self.clash_timer -= dt
                if self.break_timer["player"] > 0:
                    self.break_timer["player"] -= dt
                if self.break_timer["npc"] > 0:
                    self.break_timer["npc"] -= dt

                for key, animator in [("player", self.player_animator), ("npc", self.npc_animator)]:
                    if self.anim_delays[key]["timer"] > 0:
                        self.anim_delays[key]["timer"] -= dt
                        if self.anim_delays[key]["timer"] <= 0:
                            new_state = self.anim_delays[key]["state"]
                            animator.set_state(new_state)
                            if new_state in ["block", "hit"]:
                                self.shake_timer = 150

                self.player_animator.update(dt)
                self.npc_animator.update(dt)
                
                p_done = (self.player_animator.is_finished() or self.player_animator.current_state == "idle") and self.anim_delays["player"]["timer"] <= 0
                n_done = (self.npc_animator.is_finished() or self.npc_animator.current_state == "idle") and self.anim_delays["npc"]["timer"] <= 0
                
                if p_done and n_done:
                    if self.state.player.hp <= 0:
                        self.player_animator.set_state("death")
                    elif self.player_animator.current_state != "death":
                        self.player_animator.set_state("idle")
                        
                    if self.state.npc.hp <= 0:
                        self.npc_animator.set_state("death")
                    elif self.npc_animator.current_state != "death":
                        self.npc_animator.set_state("idle")

            if self.current_scene == "menu":
                self.draw_menu()
            elif self.current_scene == "selection":
                self.draw_character_selection()
            elif self.current_scene == "options":
                self.draw_options()
            elif self.current_scene == "battle":
                self.draw_battle()

        pygame.quit()


if __name__ == "__main__":
    GameGUI().run()